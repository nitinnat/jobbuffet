"""Invented people, employers and lines in many scripts, each a line of a résumé: (language, name, employer and title, a
sentence with Latin words, figures and a bold phrase)."""
import re

people = {
    'Polish': ('Żaneta Gąsiorowska-Łęcka', 'Starsza inżynierka, Źródło Sp. z o.o., Łódź', 'Skróciła <b>czas budowy</b> z 40 do 9 minut w PostgreSQL i Go, żeby zespół mógł wdrażać częściej.'),
    'Turkish': ('Gülşah Işıkoğlu', 'Yazılım Mühendisi, Çınar Teknoloji A.Ş., İzmir', 'Ödeme servisini <b>Kubernetes</b> üzerine taşıdı ve gecikmeyi %38 azalttı; iş akışını sadeleştirdi.'),
    'Vietnamese': ('Nguyễn Thị Diễm Quỳnh', 'Kỹ sư phần mềm, Công ty Hướng Dương, Đà Nẵng', 'Xây dựng <b>hệ thống thanh toán</b> bằng Python, giảm thời gian xử lý từ 3 giờ xuống 20 phút.'),
    'Greek': ('Ευτυχία Παπαδοπούλου', 'Μηχανικός λογισμικού, Ήλιος Α.Ε., Θεσσαλονίκη', 'Μείωσε τον <b>χρόνο απόκρισης</b> του API κατά 45% με Redis και καλύτερα ευρετήρια.'),
    'Russian': ('Ярослава Ёлкина-Щукина', 'Ведущий разработчик, ООО «Северный Ветер», Тверь', 'Сократила <b>время сборки</b> с 30 до 6 минут, настроив кэш Docker и параллельные тесты.'),
    'Ukrainian': ('Їжакевич Ґалина', 'Інженерка даних, ТОВ «Джерело», Львів', 'Перенесла <b>сховище даних</b> на PostgreSQL 16 і скоротила витрати на 27%.'),
    'Hebrew': ('נועם בן־שחר', 'מהנדסת תוכנה, מגדלור בע"מ, חיפה', 'קיצרה את <b>זמן הבנייה</b> מ-40 ל-9 דקות (Docker, Python) והובילה צוות של 5 אנשים.'),
    'Arabic': ('ليلى الأنصاري', 'مهندسة برمجيات، شركة المنارة، عمّان', 'خفّضت <b>زمن الاستجابة</b> من 900 إلى 120 مللي ثانية باستخدام Redis و PostgreSQL (الإصدار 16).'),
    'Persian': ('پریسا گل‌محمدی', 'مهندس نرم‌افزار، شرکت چشمه، شیراز', 'سامانهٔ <b>پرداخت</b> را با Python بازنویسی کرد و خطاها را ۳۵٪ کاهش داد؛ کارها ساده‌تر شد.'),
    'Hindi': ('श्रद्धा त्रिवेदी', 'वरिष्ठ सॉफ़्टवेयर इंजीनियर, क्षितिज टेक्नोलॉजी, इंदौर', 'भुगतान प्रणाली को <b>Kubernetes</b> पर स्थानांतरित किया और त्रुटियाँ 38% घटाईं; कार्यक्षमता बढ़ी।'),
    'Tamil': ('கௌசல்யா ஸ்ரீநிவாசன்', 'மென்பொருள் பொறியாளர், நெய்தல் நிறுவனம், கோயம்புத்தூர்', 'Python மூலம் <b>கட்டண முறையை</b> மாற்றி எழுதி, செயலாக்க நேரத்தை 3 மணியிலிருந்து 20 நிமிடமாகக் குறைத்தார்.'),
    'Bengali': ('শ্রাবন্তী চক্রবর্তী', 'সফটওয়্যার প্রকৌশলী, দিগন্ত প্রযুক্তি, খুলনা', 'ডেটাবেস <b>PostgreSQL</b>-এ স্থানান্তর করে খরচ 27% কমিয়েছেন এবং ত্রুটি হ্রাস করেছেন।'),
    'Telugu': ('శ్రీలక్ష్మి కొండూరు', 'సాఫ్ట్‌వేర్ ఇంజనీర్, క్షితిజ సంస్థ, విజయవాడ', 'చెల్లింపు వ్యవస్థను <b>Python</b> లో తిరిగి వ్రాసి లోపాలను 35% తగ్గించారు.'),
    'Thai': ('สุนิสา เกื้อกูลวงศ์', 'วิศวกรซอฟต์แวร์ บริษัท ต้นน้ำ จำกัด เชียงใหม่', 'ลดเวลา <b>การประมวลผล</b> จาก 3 ชั่วโมงเหลือ 20 นาทีด้วย Python และ Redis'),
    'Chinese': ('欧阳雨桐', '高级软件工程师，晨星科技有限公司，杭州', '用 Go 重写<b>支付系统</b>，把处理时间从 3 小时缩短到 20 分钟；带领 5 人团队，每月处理 1200 万笔交易，错误率下降 38%，并负责上线后的值班与复盘。'),
    'Traditional Chinese': ('歐陽曉嵐', '資深軟體工程師，晨曦科技股份有限公司，臺南', '將<b>資料倉儲</b>搬到 PostgreSQL 16，費用減少 27%；每天有 300 名分析師使用。'),
    'Japanese': ('小野寺 さくら', 'シニアエンジニア、株式会社あけぼの、仙台', '決済システムを Go で<b>書き直し</b>、処理時間を 3 時間から 20 分に短縮しました。5 人のチームを率い、毎月 1200 万件の取引を処理しています。'),
    'Korean': ('남궁하늘', '선임 소프트웨어 엔지니어, 주식회사 새벽별, 대전', '<b>결제 시스템</b>을 Go로 다시 작성하여 처리 시간을 3시간에서 20분으로 줄였습니다.'),
    'Georgian': ('ნინო ქავთარაძე', 'პროგრამისტი, შპს ცისარტყელა, ქუთაისი', 'შეამცირა <b>აწყობის დრო</b> 40-დან 9 წუთამდე Docker-ის გამოყენებით.'),
    'Armenian': ('Անահիտ Ղազարյան', 'Ծրագրավորող, Արևածագ ՍՊԸ, Գյումրի', 'Կրճատեց <b>կառուցման ժամանակը</b> 40-ից 9 րոպե Docker-ի միջոցով։'),
    'Amharic': ('ሰላማዊት ኃይለማርያም', 'የሶፍትዌር መሐንዲስ፣ ጎህ ቴክኖሎጂ፣ ሐዋሳ', 'የክፍያ ስርዓቱን በ <b>Python</b> እንደገና ጽፋ ስህተቶችን በ 35% ቀነሰች።'),
    'Symbols': ('Robin ✓ Sample', 'Engineer → Lead ★ ≥ 5 teams ▶ ☎ ✉ ⚙', 'Cut build time 40 → 9 min ✅ and <b>errors ≤ 2%</b> 🚀 🎉 👩‍💻 ⭐ ☑ ❤️ ≈ ∞ ⇒ ①'),
}


def document(language, titles=('EXPERIENCE', 'EDUCATION', 'TECHNICAL SKILLS'), **extra):
    """A small résumé of one person: the lines above under English headings."""
    name, role, sentence = people[language]
    return dict(name=name, headline=role, summary=sentence, contact=[['person@example.com', 'mailto:person@example.com'], [re.split('[,،，、፣] ?', role)[-1], '']],
                sections=[dict(title=titles[0], blocks=[dict(kind='role', text=role, date='2019 – 2024', bullet=False),
                                                        dict(kind='paragraph', text=sentence, date='', bullet=True),
                                                        dict(kind='paragraph', text=sentence.replace('b>', 'i>'), date='', bullet=True)]),
                          dict(title=titles[1], blocks=[dict(kind='line', text=role, date='', bullet=False)]),
                          dict(title=titles[2], blocks=[dict(kind='paragraph', text='<b>Languages:</b> Python, SQL, Go', date='', bullet=False)])], **extra)


def english(language):
    """An English résumé whose person and employer have names in another script."""
    name, role, _ = people[language]
    found = document(language)
    return dict(found, headline='Software Engineer', summary='Builds payment systems for ' + role + '.', sections=[
        dict(title='EXPERIENCE', blocks=[dict(kind='role', text='Software Engineer, ' + role, date='Mar 2019 – Present', bullet=False),
                                         dict(kind='paragraph', text=f'Cut invoice runs from 3 hours to 20 minutes with <b>{name}</b> (lead), and shipped 12 releases.', date='', bullet=True)]),
        *found['sections'][1:]])
