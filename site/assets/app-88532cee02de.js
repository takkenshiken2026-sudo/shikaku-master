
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
      { id: "o6-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "o6-hourei-kyotsu", grade: 16 },
      { id: "o6-hourei-rui", name: "消防関係法令（第6類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "o6-hourei-rui", grade: 16 },
      { id: "o6-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "o6-kiso-kikai", grade: 16 },
      { id: "o6-kozo-kikai", name: "構造・機能及び整備（機械）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o6-kozo-kikai", grade: 16 },
      { id: "o6-kikaku", name: "構造・機能及び整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "o6-kikaku", grade: 16 },
      { id: "o4-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "o4-hourei-kyotsu", grade: 14 },
      { id: "o4-hourei-rui", name: "消防関係法令（第4類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "o4-hourei-rui", grade: 14 },
      { id: "o4-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "o4-kiso-denki", grade: 14 },
      { id: "o4-kozo-denki", name: "構造・機能及び整備（電気）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o4-kozo-denki", grade: 14 },
      { id: "o4-kikaku", name: "構造・機能及び整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "o4-kikaku", grade: 14 },
      { id: "o1-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "o1-hourei-kyotsu", grade: 11 },
      { id: "o1-hourei-rui", name: "消防関係法令（第1類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "o1-hourei-rui", grade: 11 },
      { id: "o1-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "o1-kiso-kikai", grade: 11 },
      { id: "o1-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "o1-kiso-denki", grade: 11 },
      { id: "o1-kozo-kikai", name: "構造・機能及び整備（機械）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o1-kozo-kikai", grade: 11 },
      { id: "o1-kozo-denki", name: "構造・機能及び整備（電気）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o1-kozo-denki", grade: 11 },
      { id: "o1-kikaku", name: "構造・機能及び整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "o1-kikaku", grade: 11 },
      { id: "o7-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "o7-hourei-kyotsu", grade: 17 },
      { id: "o7-hourei-rui", name: "消防関係法令（第7類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "o7-hourei-rui", grade: 17 },
      { id: "o7-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "o7-kiso-denki", grade: 17 },
      { id: "o7-kozo-denki", name: "構造・機能及び整備（電気）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o7-kozo-denki", grade: 17 },
      { id: "o7-kikaku", name: "構造・機能及び整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "o7-kikaku", grade: 17 },
      { id: "o5-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "o5-hourei-kyotsu", grade: 15 },
      { id: "o5-hourei-rui", name: "消防関係法令（第5類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "o5-hourei-rui", grade: 15 },
      { id: "o5-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "o5-kiso-kikai", grade: 15 },
      { id: "o5-kozo-kikai", name: "構造・機能及び整備（機械）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o5-kozo-kikai", grade: 15 },
      { id: "o5-kikaku", name: "構造・機能及び整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "o5-kikaku", grade: 15 },
      { id: "o2-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "o2-hourei-kyotsu", grade: 12 },
      { id: "o2-hourei-rui", name: "消防関係法令（第2類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "o2-hourei-rui", grade: 12 },
      { id: "o2-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "o2-kiso-kikai", grade: 12 },
      { id: "o2-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "o2-kiso-denki", grade: 12 },
      { id: "o2-kozo-kikai", name: "構造・機能及び整備（機械）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o2-kozo-kikai", grade: 12 },
      { id: "o2-kozo-denki", name: "構造・機能及び整備（電気）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o2-kozo-denki", grade: 12 },
      { id: "o2-kikaku", name: "構造・機能及び整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "o2-kikaku", grade: 12 },
      { id: "k1-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "k1-hourei-kyotsu", grade: 21 },
      { id: "k1-hourei-rui", name: "消防関係法令（第1類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "k1-hourei-rui", grade: 21 },
      { id: "k1-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "k1-kiso-kikai", grade: 21 },
      { id: "k1-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "k1-kiso-denki", grade: 21 },
      { id: "k1-kozo-kikai", name: "構造・機能及び工事・整備（機械）", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "k1-kozo-kikai", grade: 21 },
      { id: "k1-kozo-denki", name: "構造・機能及び工事・整備（電気）", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "k1-kozo-denki", grade: 21 },
      { id: "k1-kikaku", name: "構造・機能及び工事・整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "k1-kikaku", grade: 21 },
      { id: "k1-seizu", name: "製図対策（計算・判断）", aliases: ["製図", "製図対策"], legacyGlossaryCat: "k1-seizu", grade: 21 },
      { id: "k5-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "k5-hourei-kyotsu", grade: 25 },
      { id: "k5-hourei-rui", name: "消防関係法令（第5類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "k5-hourei-rui", grade: 25 },
      { id: "k5-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "k5-kiso-kikai", grade: 25 },
      { id: "k5-kozo-kikai", name: "構造・機能及び工事・整備（機械）", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "k5-kozo-kikai", grade: 25 },
      { id: "k5-kikaku", name: "構造・機能及び工事・整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "k5-kikaku", grade: 25 },
      { id: "k5-seizu", name: "製図対策（計算・判断）", aliases: ["製図", "製図対策"], legacyGlossaryCat: "k5-seizu", grade: 25 },
      { id: "k2-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "k2-hourei-kyotsu", grade: 22 },
      { id: "k2-hourei-rui", name: "消防関係法令（第2類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "k2-hourei-rui", grade: 22 },
      { id: "k2-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "k2-kiso-kikai", grade: 22 },
      { id: "k2-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "k2-kiso-denki", grade: 22 },
      { id: "k2-kozo-kikai", name: "構造・機能及び工事・整備（機械）", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "k2-kozo-kikai", grade: 22 },
      { id: "k2-kozo-denki", name: "構造・機能及び工事・整備（電気）", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "k2-kozo-denki", grade: 22 },
      { id: "k2-kikaku", name: "構造・機能及び工事・整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "k2-kikaku", grade: 22 },
      { id: "k2-seizu", name: "製図対策（計算・判断）", aliases: ["製図", "製図対策"], legacyGlossaryCat: "k2-seizu", grade: 22 },
      { id: "o3-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "o3-hourei-kyotsu", grade: 13 },
      { id: "o3-hourei-rui", name: "消防関係法令（第3類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "o3-hourei-rui", grade: 13 },
      { id: "o3-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "o3-kiso-kikai", grade: 13 },
      { id: "o3-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "o3-kiso-denki", grade: 13 },
      { id: "o3-kozo-kikai", name: "構造・機能及び整備（機械）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o3-kozo-kikai", grade: 13 },
      { id: "o3-kozo-denki", name: "構造・機能及び整備（電気）", aliases: ["構造・機能", "整備"], legacyGlossaryCat: "o3-kozo-denki", grade: 13 },
      { id: "o3-kikaku", name: "構造・機能及び整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "o3-kikaku", grade: 13 },
      { id: "k3-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "k3-hourei-kyotsu", grade: 23 },
      { id: "k3-hourei-rui", name: "消防関係法令（第3類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "k3-hourei-rui", grade: 23 },
      { id: "k3-kiso-kikai", name: "基礎的知識（機械）", aliases: ["基礎的知識", "機械"], legacyGlossaryCat: "k3-kiso-kikai", grade: 23 },
      { id: "k3-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "k3-kiso-denki", grade: 23 },
      { id: "k3-kozo-kikai", name: "構造・機能及び工事・整備（機械）", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "k3-kozo-kikai", grade: 23 },
      { id: "k3-kozo-denki", name: "構造・機能及び工事・整備（電気）", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "k3-kozo-denki", grade: 23 },
      { id: "k3-kikaku", name: "構造・機能及び工事・整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "k3-kikaku", grade: 23 },
      { id: "k3-seizu", name: "製図対策（計算・判断）", aliases: ["製図", "製図対策"], legacyGlossaryCat: "k3-seizu", grade: 23 },
      { id: "kt-kasai", name: "火災及び防火", aliases: ["火災及び防火", "防火"], legacyGlossaryCat: "kt-kasai", grade: 20 },
      { id: "kt-kozo", name: "構造・機能及び工事・整備", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "kt-kozo", grade: 20 },
      { id: "kt-hourei", name: "消防関係法令", aliases: ["消防関係法令", "法令"], legacyGlossaryCat: "kt-hourei", grade: 20 },
      { id: "k4-hourei-kyotsu", name: "消防関係法令（共通）", aliases: ["消防関係法令", "法令共通"], legacyGlossaryCat: "k4-hourei-kyotsu", grade: 24 },
      { id: "k4-hourei-rui", name: "消防関係法令（第4類）", aliases: ["消防関係法令", "法令類別"], legacyGlossaryCat: "k4-hourei-rui", grade: 24 },
      { id: "k4-kiso-denki", name: "基礎的知識（電気）", aliases: ["基礎的知識", "電気"], legacyGlossaryCat: "k4-kiso-denki", grade: 24 },
      { id: "k4-kozo-denki", name: "構造・機能及び工事・整備（電気）", aliases: ["構造・機能", "工事・整備"], legacyGlossaryCat: "k4-kozo-denki", grade: 24 },
      { id: "k4-kikaku", name: "構造・機能及び工事・整備（規格）", aliases: ["規格", "規格省令"], legacyGlossaryCat: "k4-kikaku", grade: 24 },
      { id: "k4-seizu", name: "製図対策（計算・判断）", aliases: ["製図", "製図対策"], legacyGlossaryCat: "k4-seizu", grade: 24 }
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
