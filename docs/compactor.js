/* context-compactor, browser and Node port of context_compactor/core.py.
 *
 * Same algorithm, same constants, same output. tests/test_parity.py runs both
 * on hundreds of random chats and fails if the results differ at all.
 * Keep the two files in step.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ContextCompactor = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var OVERHEAD = 4;
  var SUMMARY_BULLETS_PER_MESSAGE = 3;
  var BULLET_MAX_CHARS = 200;
  var MIN_BULLET_SCORE = 3;
  var TOOL_PENALTY = 3;
  var CUES = new Set(
    ('must never always decided decision agreed prefer prefers deadline because ' +
      "required limit budget only cannot can't dont don't important remember note todo").split(' ')
  );

  var WS_SPLIT = /[ \t\r\n]+/;
  var WS_ALL = /[ \t\r\n]+/g;
  var WS_ENDS = /^[ \t\r\n]+|[ \t\r\n]+$/g;
  var SENT_SPLIT = /(?<=[.!?])[ \t\r\n]+|[\r\n]+/;
  var CAP = /^[A-Z][A-Za-z0-9_-]*$/;
  var STRIP_ENDS = /^[.,;:!?()\[\]{}"']+|[.,;:!?()\[\]{}"']+$/g;

  function CompactError(message) {
    this.name = 'CompactError';
    this.message = message;
    this.stack = new Error(message).stack;
  }
  CompactError.prototype = Object.create(Error.prototype);
  CompactError.prototype.constructor = CompactError;

  function cpLen(s) {
    var n = 0;
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i);
      if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length) {
        var d = s.charCodeAt(i + 1);
        if (d >= 0xdc00 && d <= 0xdfff) i++;
      }
      n++;
    }
    return n;
  }

  function cpSlice(s, a, b) {
    return Array.from(s).slice(a, b).join('');
  }

  function estimateTokens(text) {
    return Math.ceil(cpLen(text) / 4);
  }

  function messageTokens(m) {
    return estimateTokens(m.content) + OVERHEAD;
  }

  function totalTokens(messages) {
    var t = 0;
    for (var i = 0; i < messages.length; i++) t += messageTokens(messages[i]);
    return t;
  }

  function normalize(text) {
    return text.toLowerCase().replace(WS_ALL, ' ').replace(WS_ENDS, '');
  }

  function words(s) {
    return s.split(WS_SPLIT).filter(function (t) { return t.length > 0; });
  }

  function scoreSentence(sentence, role) {
    var tokens = words(sentence);
    var nums = 0, caps = 0, idents = 0, cue = false;
    for (var i = 0; i < tokens.length; i++) {
      var raw = tokens[i];
      var word = raw.replace(STRIP_ENDS, '');
      if (!word) continue;
      if (/[0-9]/.test(word)) nums++;
      if (i > 0 && CAP.test(word)) caps++;
      if (CUES.has(word.toLowerCase())) cue = true;
      if (raw.indexOf('/') >= 0 || raw.indexOf('_') >= 0 || raw.indexOf('@') >= 0 ||
          raw.indexOf('http') === 0 || raw.indexOf('()') >= 0) idents++;
    }
    var base = Math.min(nums, 4) * 2 + Math.min(caps, 3) * 2 + (cue ? 3 : 0) + Math.min(idents, 2) * 2;
    if (base === 0) return 0;
    var score = base + (role === 'user' ? 1 : 0);
    if (role === 'tool' || role === 'function') score -= TOOL_PENALTY;
    return score;
  }

  function sentences(text) {
    var out = [];
    var pieces = text.split(SENT_SPLIT);
    for (var i = 0; i < pieces.length; i++) {
      var p = pieces[i];
      if (p === undefined) continue;
      p = p.replace(WS_ENDS, '');
      if (p) out.push(p);
    }
    return out;
  }

  function clip(text) {
    if (cpLen(text) > BULLET_MAX_CHARS) return cpSlice(text, 0, BULLET_MAX_CHARS - 1) + '\u2026';
    return text;
  }

  function truncateMiddle(text, limit) {
    var chars = Array.from(text);
    var head = Math.floor((limit * 6) / 10);
    var tail = limit - head;
    var cut = chars.length - limit;
    return chars.slice(0, head).join('') + '\n[\u2026 ' + cut + ' chars cut \u2026]\n' +
      chars.slice(chars.length - tail).join('');
  }

  function checkFacts(messages, facts) {
    var hay = messages.map(function (m) { return m.content; }).join('\n').toLowerCase();
    var kept = [], lost = [];
    facts.forEach(function (f) { (hay.indexOf(f.toLowerCase()) >= 0 ? kept : lost).push(f); });
    return { kept: kept, lost: lost };
  }

  function isInt(v) {
    return typeof v === 'number' && isFinite(v) && Math.floor(v) === v;
  }

  function validate(messages, budget, keepLast, maxToolChars) {
    if (!Array.isArray(messages)) throw new CompactError('messages must be a list');
    messages.forEach(function (m, i) {
      if (m === null || typeof m !== 'object' || Array.isArray(m)) throw new CompactError('message ' + i + ' is not an object');
      if (typeof m.role !== 'string') throw new CompactError('message ' + i + ' has no string role');
      if (typeof m.content !== 'string') {
        throw new CompactError('message ' + i + ': content must be a string (structured content blocks are not supported)');
      }
    });
    [['budget', budget], ['keep_last', keepLast], ['max_tool_chars', maxToolChars]].forEach(function (p) {
      if (!isInt(p[1])) throw new CompactError(p[0] + ' must be an integer');
    });
    if (budget < 1) throw new CompactError('budget must be at least 1');
    if (keepLast < 0) throw new CompactError('keep_last cannot be negative');
    if (maxToolChars < 20) throw new CompactError('max_tool_chars must be at least 20');
  }

  function compact(messages, budget, options) {
    options = options || {};
    var keepLast = options.keep_last === undefined ? 4 : options.keep_last;
    var pins = options.pins || [];
    var maxToolChars = options.max_tool_chars === undefined ? 600 : options.max_tool_chars;
    var summaryRole = options.summary_role || 'system';
    var checks = options.checks || [];

    validate(messages, budget, keepLast, maxToolChars);
    var pinRes;
    try {
      pinRes = pins.map(function (p) { return new RegExp(p, 'i'); });
    } catch (err) {
      throw new CompactError('bad --pin pattern: ' + err.message);
    }

    var n = messages.length;
    var entries = [];
    var counts = { system: 0, recent: 0, pinned: 0 };
    var finalState = [];
    messages.forEach(function (m, i) {
      var state;
      if (m.role === 'system') { state = 'protected'; counts.system++; }
      else if (i >= n - keepLast) { state = 'protected'; counts.recent++; }
      else if (m.pinned === true || pinRes.some(function (r) { return r.test(m.content); })) {
        state = 'protected'; counts.pinned++;
      } else state = 'kept';
      entries.push({ i: i, msg: m, state: state });
      finalState.push(state);
    });

    var before = totalTokens(messages);
    var steps = [];
    function current() { return totalTokens(entries.map(function (e) { return e.msg; })); }

    // 1. dedupe: keep the latest copy
    if (current() > budget) {
      var start = current();
      var seen = new Set();
      var drop = new Set();
      for (var r = entries.length - 1; r >= 0; r--) {
        var e = entries[r];
        if (e.state !== 'kept') continue;
        var norm = normalize(e.msg.content);
        if (!norm) continue;
        var key = e.msg.role + '\u0000' + norm;
        if (seen.has(key)) drop.add(e.i);
        seen.add(key);
      }
      if (drop.size) {
        drop.forEach(function (i) { finalState[i] = 'duplicate'; });
        entries = entries.filter(function (x) { return !drop.has(x.i); });
        steps.push({ name: 'dedupe', messages: drop.size, saved_tokens: start - current() });
      }
    }

    // 2. truncate long tool output
    if (current() > budget) {
      var start2 = current();
      var cut = 0;
      entries.forEach(function (x) {
        var m = x.msg;
        if (x.state === 'kept' && (m.role === 'tool' || m.role === 'function') && cpLen(m.content) > maxToolChars) {
          var copy = Object.assign({}, m);
          copy.content = truncateMiddle(m.content, maxToolChars);
          x.msg = copy;
          x.state = 'truncated';
          finalState[x.i] = 'truncated';
          cut++;
        }
      });
      if (cut) steps.push({ name: 'truncate', messages: cut, saved_tokens: start2 - current() });
    }

    // 3. summarize what is left of the old messages
    if (current() > budget) {
      var start3 = current();
      var old = entries.filter(function (x) { return x.state === 'kept' || x.state === 'truncated'; });
      if (old.length) {
        var bullets = [];
        var seenSentences = new Set();
        old.forEach(function (x, pos) {
          var m = x.msg;
          var scored = [];
          sentences(m.content).forEach(function (s, sIdx) {
            var nrm = normalize(s);
            if (s.indexOf('[\u2026') === 0 || seenSentences.has(nrm)) return;
            seenSentences.add(nrm);
            var sc = scoreSentence(s, m.role);
            var ntok = words(s).length;
            if (sc >= MIN_BULLET_SCORE && (ntok >= 3 || sc >= 4)) scored.push([sc, sIdx, s]);
          });
          scored.sort(function (a, b) { return (b[0] - a[0]) || (a[1] - b[1]); });
          scored.slice(0, SUMMARY_BULLETS_PER_MESSAGE).forEach(function (t) {
            bullets.push([t[0], pos * 100000 + t[1], m.role + ': ' + clip(t[2])]);
          });
        });

        var oldIds = new Set(old.map(function (x) { return x.i; }));
        var others = entries.filter(function (x) { return !oldIds.has(x.i); }).map(function (x) { return x.msg; });
        var k = old.length;
        var room = budget - totalTokens(others) - OVERHEAD -
          estimateTokens('[Compacted: ' + k + ' earlier messages, key lines kept]\n');
        var chosen = [];
        var used = 0;
        bullets.slice().sort(function (a, b) { return (b[0] - a[0]) || (a[1] - b[1]); }).forEach(function (b) {
          var cost = estimateTokens('- ' + b[2] + '\n');
          if (used + cost > room) return;
          chosen.push(b);
          used += cost;
        });

        var build = function (items) {
          var sorted = items.slice().sort(function (a, b) { return a[1] - b[1]; });
          if (sorted.length) {
            return '[Compacted: ' + k + ' earlier messages, key lines kept]\n' +
              sorted.map(function (b) { return '- ' + b[2]; }).join('\n');
          }
          return '[Compacted: ' + k + ' earlier messages dropped]';
        };

        // every bullet was costed with a round-up, so this never exceeds the room
        var summary = { role: summaryRole, content: build(chosen) };

        var first = old[0].i;
        var placed = false;
        var next = [];
        entries.forEach(function (x) {
          if (oldIds.has(x.i)) {
            if (!placed) { next.push({ i: first, msg: summary, state: 'summary' }); placed = true; }
            finalState[x.i] = 'summarized';
          } else next.push(x);
        });
        if (totalTokens(others) + messageTokens(summary) > budget) {
          next = next.filter(function (x) { return x.state !== 'summary'; });
        }
        entries = next;
        steps.push({ name: 'summarize', messages: k, saved_tokens: start3 - current() });
      }
    }

    var out = entries.map(function (x) { return x.msg; });
    var after = totalTokens(out);
    var report = {
      budget: budget,
      before_tokens: before,
      after_tokens: after,
      before_messages: n,
      after_messages: out.length,
      fits: after <= budget,
      steps: steps,
      protected: counts,
      messages: messages.map(function (m, i) {
        return { index: i, role: m.role, tokens: messageTokens(m), state: finalState[i] };
      }),
      facts: checkFacts(out, checks)
    };
    return { messages: out, report: report };
  }

  return {
    compact: compact,
    checkFacts: checkFacts,
    estimateTokens: estimateTokens,
    messageTokens: messageTokens,
    totalTokens: totalTokens,
    CompactError: CompactError
  };
});
