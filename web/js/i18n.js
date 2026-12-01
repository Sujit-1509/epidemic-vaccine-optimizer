/* Interface language for navigation and controls (English, Hindi, Marathi).
   Explanations, tables and generated insights stay in English.
   Translations are first drafts and should be checked by a native speaker. */
const I18N = {
  en: {
    overview: "Overview", plan: "Action plan", spread: "Spread forecast", alloc: "Allocation", logi: "Logistics",
    contain: "Containment", lab: "Algorithms", risk: "Risk & capacity", scen: "Scenarios", viz: "Visualizer",
    import: "Import", export: "Export ▾", export_json: "Network (JSON)", export_csv: "Areas and roads (CSV)",
    report: "Report (PDF)", sect_region: "Region", sect_epidemic: "Epidemic", sect_vaccine: "Vaccine supply",
    sect_logistics: "Logistics", sect_containment: "Containment", dataset: "Dataset", areas: "Areas",
    random_seed: "Random seed", origin: "Outbreak origin", origin_hint: "Or click an area on the map.",
    r0: "Reproduction number R₀", mobility: "Travel between areas", horizon: "Planning horizon",
    budget: "Doses available (% of population)", efficacy: "Vaccine efficacy", coverage: "Coverage ceiling per area",
    admin_rate: "Clinic throughput (% pop/day)", speed: "Truck speed", closure_day: "Lockdown starts",
    protect_value: "Weight on protecting areas", run: "Run analysis", loading: "Running epidemic model and optimizer",
    theme: "Dark mode", language: "Language",
  },
  hi: {
    overview: "अवलोकन", plan: "कार्य योजना", spread: "प्रसार पूर्वानुमान", alloc: "आवंटन", logi: "लॉजिस्टिक्स",
    contain: "नियंत्रण", lab: "एल्गोरिदम", risk: "जोखिम और क्षमता", scen: "परिदृश्य", viz: "विज़ुअलाइज़र",
    import: "आयात करें", export: "निर्यात ▾", export_json: "नेटवर्क (JSON)", export_csv: "क्षेत्र और सड़कें (CSV)",
    report: "रिपोर्ट (PDF)", sect_region: "क्षेत्र", sect_epidemic: "महामारी", sect_vaccine: "टीका आपूर्ति",
    sect_logistics: "लॉजिस्टिक्स", sect_containment: "नियंत्रण", dataset: "डेटासेट", areas: "क्षेत्रों की संख्या",
    random_seed: "रैंडम सीड", origin: "प्रकोप का स्रोत", origin_hint: "या मानचित्र पर किसी क्षेत्र पर क्लिक करें।",
    r0: "प्रजनन संख्या R₀", mobility: "क्षेत्रों के बीच आवाजाही", horizon: "योजना अवधि",
    budget: "उपलब्ध खुराकें (जनसंख्या का %)", efficacy: "टीके की प्रभावशीलता", coverage: "प्रति क्षेत्र अधिकतम कवरेज",
    admin_rate: "क्लिनिक क्षमता (जनसंख्या %/दिन)", speed: "ट्रक की गति", closure_day: "लॉकडाउन की शुरुआत",
    protect_value: "क्षेत्रों की सुरक्षा का महत्व", run: "विश्लेषण चलाएँ", loading: "महामारी मॉडल और ऑप्टिमाइज़र चल रहे हैं",
    theme: "डार्क मोड", language: "भाषा",
  },
  mr: {
    overview: "आढावा", plan: "कृती आराखडा", spread: "प्रसाराचा अंदाज", alloc: "वाटप", logi: "वाहतूक व्यवस्था",
    contain: "प्रतिबंध", lab: "अल्गोरिदम", risk: "जोखीम व क्षमता", scen: "परिस्थिती", viz: "व्हिज्युअलायझर",
    import: "आयात करा", export: "निर्यात ▾", export_json: "नेटवर्क (JSON)", export_csv: "क्षेत्रे व रस्ते (CSV)",
    report: "अहवाल (PDF)", sect_region: "प्रदेश", sect_epidemic: "साथरोग", sect_vaccine: "लस पुरवठा",
    sect_logistics: "वाहतूक व्यवस्था", sect_containment: "प्रतिबंध", dataset: "डेटासेट", areas: "क्षेत्रांची संख्या",
    random_seed: "रँडम सीड", origin: "उद्रेकाचे उगमस्थान", origin_hint: "किंवा नकाशावरील क्षेत्रावर क्लिक करा.",
    r0: "पुनरुत्पादन संख्या R₀", mobility: "क्षेत्रांमधील प्रवास", horizon: "नियोजन कालावधी",
    budget: "उपलब्ध मात्रा (लोकसंख्येच्या %)", efficacy: "लसीची परिणामकारकता", coverage: "प्रति क्षेत्र कमाल व्याप्ती",
    admin_rate: "दवाखाना क्षमता (लोकसंख्या %/दिवस)", speed: "ट्रकचा वेग", closure_day: "टाळेबंदीची सुरुवात",
    protect_value: "क्षेत्र संरक्षणाचे महत्त्व", run: "विश्लेषण चालवा", loading: "साथरोग मॉडेल व ऑप्टिमायझर चालू आहे",
    theme: "डार्क मोड", language: "भाषा",
  },
};

function applyLang(lang) {
  if (!I18N[lang]) lang = "en";
  const dict = I18N[lang];
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = dict[el.dataset.i18n] || I18N.en[el.dataset.i18n] || el.textContent; });
  document.querySelectorAll("[data-i18n-title]").forEach(el => { el.title = dict[el.dataset.i18nTitle] || I18N.en[el.dataset.i18nTitle]; el.setAttribute("aria-label", el.title); });
  try { localStorage.setItem("epiroute_lang", lang); } catch (e) { /* private mode */ }
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
  try { localStorage.setItem("epiroute_theme", theme); } catch (e) { /* private mode */ }
}

function savedPref(key, fallback) { try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; } }

/* apply the theme before the page paints, so dark mode doesn't flash white */
applyTheme(savedPref("epiroute_theme", window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
