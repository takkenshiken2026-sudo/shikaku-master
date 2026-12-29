
var SITE_CONFIG = window.SITE_CONFIG || {};
var FIELDS = (Array.isArray(SITE_CONFIG.fields) && SITE_CONFIG.fields.length)
  ? SITE_CONFIG.fields.map(function(f){
      return {
        id: String(f.id),
        name: String(f.name || f.id),
        aliases: Array.isArray(f.aliases) ? f.aliases.map(String) : [],
        legacyGlossaryCat: String(f.legacyGlossaryCat || f.id),
        grade: Number(f.grade || 1)
      };
    })
  : /*INDEX_FIELDS_FALLBACK*/ [
      { id: "g3-yomi", name: "読み", aliases: ["読み"], legacyGlossaryCat: "g3-yomi", grade: 3 },
      { id: "g3-doon-dokun", name: "同音・同訓異字", aliases: ["同音異字", "同訓異字"], legacyGlossaryCat: "g3-doon-dokun", grade: 3 },
      { id: "g3-shikibetsu", name: "漢字識別", aliases: ["漢字識別"], legacyGlossaryCat: "g3-shikibetsu", grade: 3 },
      { id: "g3-jukugo-kosei", name: "熟語の構成", aliases: ["熟語の構成"], legacyGlossaryCat: "g3-jukugo-kosei", grade: 3 },
      { id: "g3-bushu", name: "部首", aliases: ["部首"], legacyGlossaryCat: "g3-bushu", grade: 3 },
      { id: "g3-taigigo-ruigigo", name: "対義語・類義語", aliases: ["対義語", "類義語"], legacyGlossaryCat: "g3-taigigo-ruigigo", grade: 3 },
      { id: "g3-okurigana", name: "送り仮名", aliases: ["送り仮名"], legacyGlossaryCat: "g3-okurigana", grade: 3 },
      { id: "g3-yojijukugo", name: "四字熟語", aliases: ["四字熟語"], legacyGlossaryCat: "g3-yojijukugo", grade: 3 },
      { id: "g3-gojiteisei", name: "誤字訂正", aliases: ["誤字訂正"], legacyGlossaryCat: "g3-gojiteisei", grade: 3 },
      { id: "g3-kakitori", name: "書き取り", aliases: ["書き取り"], legacyGlossaryCat: "g3-kakitori", grade: 3 },
      { id: "g25-yomi", name: "読み", aliases: ["読み"], legacyGlossaryCat: "g25-yomi", grade: 25 },
      { id: "g25-onkun", name: "音読みと訓読み", aliases: ["音読み", "訓読み"], legacyGlossaryCat: "g25-onkun", grade: 25 },
      { id: "g25-jukugo-kosei", name: "熟語の構成", aliases: ["熟語の構成"], legacyGlossaryCat: "g25-jukugo-kosei", grade: 25 },
      { id: "g25-yojijukugo", name: "四字熟語", aliases: ["四字熟語"], legacyGlossaryCat: "g25-yojijukugo", grade: 25 },
      { id: "g25-taigigo-ruigigo", name: "対義語・類義語", aliases: ["対義語", "類義語"], legacyGlossaryCat: "g25-taigigo-ruigigo", grade: 25 },
      { id: "g25-doon-dokun", name: "同音・同訓異字", aliases: ["同音異字", "同訓異字"], legacyGlossaryCat: "g25-doon-dokun", grade: 25 },
      { id: "g25-gojiteisei", name: "誤字訂正", aliases: ["誤字訂正"], legacyGlossaryCat: "g25-gojiteisei", grade: 25 },
      { id: "g25-okurigana", name: "送り仮名", aliases: ["送り仮名"], legacyGlossaryCat: "g25-okurigana", grade: 25 },
      { id: "g25-kakitori", name: "書き取り", aliases: ["書き取り"], legacyGlossaryCat: "g25-kakitori", grade: 25 },
      { id: "g2-yomi", name: "読み", aliases: ["読み"], legacyGlossaryCat: "g2-yomi", grade: 2 },
      { id: "g2-onkun", name: "音読みと訓読み", aliases: ["音読み", "訓読み"], legacyGlossaryCat: "g2-onkun", grade: 2 },
      { id: "g2-jukugo-kosei", name: "熟語の構成", aliases: ["熟語の構成"], legacyGlossaryCat: "g2-jukugo-kosei", grade: 2 },
      { id: "g2-yojijukugo", name: "四字熟語", aliases: ["四字熟語"], legacyGlossaryCat: "g2-yojijukugo", grade: 2 },
      { id: "g2-taigigo-ruigigo", name: "対義語・類義語", aliases: ["対義語", "類義語"], legacyGlossaryCat: "g2-taigigo-ruigigo", grade: 2 },
      { id: "g2-doon-dokun", name: "同音・同訓異字", aliases: ["同音異字", "同訓異字"], legacyGlossaryCat: "g2-doon-dokun", grade: 2 },
      { id: "g2-gojiteisei", name: "誤字訂正", aliases: ["誤字訂正"], legacyGlossaryCat: "g2-gojiteisei", grade: 2 },
      { id: "g2-okurigana", name: "送り仮名", aliases: ["送り仮名"], legacyGlossaryCat: "g2-okurigana", grade: 2 },
      { id: "g2-kakitori", name: "書き取り", aliases: ["書き取り"], legacyGlossaryCat: "g2-kakitori", grade: 2 },
      { id: "g4-yomi", name: "読み", aliases: ["読み"], legacyGlossaryCat: "g4-yomi", grade: 4 },
      { id: "g4-doon-dokun", name: "同音・同訓異字", aliases: ["同音異字", "同訓異字"], legacyGlossaryCat: "g4-doon-dokun", grade: 4 },
      { id: "g4-shikibetsu", name: "漢字識別", aliases: ["漢字識別"], legacyGlossaryCat: "g4-shikibetsu", grade: 4 },
      { id: "g4-jukugo-kosei", name: "熟語の構成", aliases: ["熟語の構成"], legacyGlossaryCat: "g4-jukugo-kosei", grade: 4 },
      { id: "g4-bushu", name: "部首", aliases: ["部首"], legacyGlossaryCat: "g4-bushu", grade: 4 },
      { id: "g4-taigigo-ruigigo", name: "対義語・類義語", aliases: ["対義語", "類義語"], legacyGlossaryCat: "g4-taigigo-ruigigo", grade: 4 },
      { id: "g4-okurigana", name: "送り仮名", aliases: ["送り仮名"], legacyGlossaryCat: "g4-okurigana", grade: 4 },
      { id: "g4-yojijukugo", name: "四字熟語", aliases: ["四字熟語"], legacyGlossaryCat: "g4-yojijukugo", grade: 4 },
      { id: "g4-gojiteisei", name: "誤字訂正", aliases: ["誤字訂正"], legacyGlossaryCat: "g4-gojiteisei", grade: 4 },
      { id: "g4-kakitori", name: "書き取り", aliases: ["書き取り"], legacyGlossaryCat: "g4-kakitori", grade: 4 },
      { id: "g5-yomi", name: "読み", aliases: ["読み"], legacyGlossaryCat: "g5-yomi", grade: 5 },
      { id: "g5-bushu", name: "部首と部首名", aliases: ["部首", "部首名"], legacyGlossaryCat: "g5-bushu", grade: 5 },
      { id: "g5-hitsujun-kakusu", name: "筆順・画数", aliases: ["筆順", "画数"], legacyGlossaryCat: "g5-hitsujun-kakusu", grade: 5 },
      { id: "g5-okurigana", name: "送り仮名", aliases: ["送り仮名"], legacyGlossaryCat: "g5-okurigana", grade: 5 },
      { id: "g5-onkun-kumiawase", name: "音と訓", aliases: ["音と訓", "音読み", "訓読み"], legacyGlossaryCat: "g5-onkun-kumiawase", grade: 5 },
      { id: "g5-yojijukugo", name: "四字熟語", aliases: ["四字熟語"], legacyGlossaryCat: "g5-yojijukugo", grade: 5 },
      { id: "g5-taigigo-ruigigo", name: "対義語・類義語", aliases: ["対義語", "類義語"], legacyGlossaryCat: "g5-taigigo-ruigigo", grade: 5 },
      { id: "g5-jukugo-tsukuri", name: "熟語作り", aliases: ["熟語作り"], legacyGlossaryCat: "g5-jukugo-tsukuri", grade: 5 },
      { id: "g5-jukugo-kosei", name: "熟語の構成", aliases: ["熟語の構成"], legacyGlossaryCat: "g5-jukugo-kosei", grade: 5 },
      { id: "g5-doon-dokun", name: "同音・同訓異字", aliases: ["同音異字", "同訓異字"], legacyGlossaryCat: "g5-doon-dokun", grade: 5 },
      { id: "g5-kakitori", name: "書き取り", aliases: ["書き取り"], legacyGlossaryCat: "g5-kakitori", grade: 5 }
    ] /*/INDEX_FIELDS_FALLBACK*/;
function getFieldLabel(fieldId){
  var f = FIELDS.find(function(x){ return x.id === fieldId; });
  return f ? f.name : (fieldId || '—');
}
function getFieldIds(){ return FIELDS.map(function(f){ return f.id; }); }
function buildEvenFieldDistribution(total){
  var ids = getFieldIds();
  var dist = {};
  if(!ids.length) return dist;
  ids.forEach(function(id, idx){ dist[id] = Math.floor(total / ids.length) + (idx < (total % ids.length) ? 1 : 0); });
  return dist;
}
function applyCsvImportedQuestions() {
  if (typeof CSV_IMPORTED_QUESTIONS === 'undefined' || !Array.isArray(CSV_IMPORTED_QUESTIONS)) return;
  var rows = CSV_IMPORTED_QUESTIONS;
  var practiceSet = (typeof CSV_IMPORTED_PRACTICE_POOL_YEARS !== 'undefined' && Array.isArray(CSV_IMPORTED_PRACTICE_POOL_YEARS))
    ? new Set(CSV_IMPORTED_PRACTICE_POOL_YEARS) : new Set();
  BASE_QUESTIONS = rows.filter(function (q) {
    return q && q.year != null && q.year !== '' && !practiceSet.has(q.year);
  });
  QUESTIONS = rows.slice();
  var yset = new Set();
  BASE_QUESTIONS.forEach(function (q) {
    if (q.year != null && q.year !== '') yset.add(q.year);
  });
  YEARS = Array.from(yset).sort(function (a, b) { return b - a; });
}
