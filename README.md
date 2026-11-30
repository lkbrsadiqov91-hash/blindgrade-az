# BlindGrade AZ - Universitet Qrup Tədris, Anonim Rubrik Qiymətləndirmə və Şəxsi Tələbə Portalı

**BlindGrade AZ** universitetlər üçün hazırlanmış çoxrollu imtahan, tələbə qrupları, anonim yoxlama və nəticə idarəetmə portalıdır (Blackboard və Canvas rahatlığında). Sistem tədris prosesini qruplar və fənlər üzrə təşkil edir, tələbələrə tyutor tərəfindən ilkin şifrəli hesablar təyin edir (ilk girişdə məcburi şifrə dəyişməsi ilə), imtahan işlərini unikal kriptoqrafik anonim kodlarla (**ANON-XXXX**) şifrələyir, çəkili rubrik meyarları üzrə obyektiv qiymətləndirir və tyutor təsdiqindən sonra nəticələri hər bir tələbənin şəxsi kabinetinə və bildiriş qutusuna çatdırır.

---

## 🌟 Əsas Xüsusiyyətlər

1. **Qrup Tədris İdarəetməsi və Tyutor Tərəfindən Hesabların Açılması**:
   - **Tələbə Qrupları**: Tyutor akademik qruplar yaradır (məsələn: `Qrup-101`, `Qrup-202`) və həmin qrupa aid olan bütün tədris fənlərini əlavə edir (məsələn: *Riyazi Analiz*, *Diskret Riyaziyyat*, *Alqoritmlər və Məlumat Strukturları*, *Akademik Xarici Dil*).
   - **İlkin Şifrə və Hesab Təyini**: Tyutor tələbələr üçün şəxsi e-poçt hesabı və ilkin şifrə təyin edir. Hesab `must_change_password = True` kimi qeyd olunur.
   - **İlk Girişdə Məcburi Şifrə Dəyişməsi**: Tələbə tyutorun verdiyi ilkin şifrə ilə sistemə daxil olduqda, sistem avtomatik olaraq məcburi şifrə dəyişmə modalını açır. Tələbə öz yeni daimi şifrəsini təyin etdikdən sonra şəxsi kabinetinə tam giriş əldə edir.

2. **Şəxsi Hesablar və Ciddi Giriş İzolyasiyası**:
   - Hər bir **Tyutor**, **Müəllim** və **Tələbə** öz şəxsi e-poçtu və şifrəsi ilə (`hashlib.pbkdf2_hmac` və `salted sha256` şifrələnməsi) daxil olur.
   - **Tələbə**: Yalnız öz qrupunun fənlərini, **Midterm** və **Final** ballarını, rubrik təhlilini və bildirişlərini görür; heç vaxt digər tələbələrin şəxsi məlumatlarını və ya anonim kodlarını görə bilməz.
   - **Müəllim**: Yalnız ona təyin edilmiş anonim imtahan vərəqlərini (`ANON-XXXX`) görür; tələbələrin adları, soyadları və e-poçtları müəllimdən tamamilə gizlədilir.
   - **Tyutor**: Bütün imtahan prosesini koordinasiya edir, vərəqləri yükləyir, anonim kodlar təyin edir, yoxlama bitdikdən sonra nəticələri açır və tələbələrə çatdırır.

3. **Tam Universitet İmtahan və Anonim Rubrik İş Axını**:
   - **Tyutor Kabineti**: Qrupların idarəsi, fənn və imtahan (**Midterm** və ya **Final**) yaradılması, tələbə vərəqlərinin (.pdf / şəkil) yüklənməsi, unikal `ANON-XXXX` kodunun generasiyası, müəllimin növbəsinə göndərilməsi və sonda "Aç və Tələbələrə Çatdır" əməliyyatı.
   - **Müəllim Kabineti**: Anonim vərəqlərin nəzərdən keçirilməsi, çəkili rubrik meyarları (məs: Alqoritm məntiqi, Kod strukturu, Big-O mürəkkəbliyi) üzrə balların təyini, rəy yazılması və təsdiqlənməsi.
   - **Tələbə Kabineti**: Qrupa aid bütün fənlər üzrə kartlar, **Midterm** və **Final** imtahanları üzrə toplanmış ballar, rubrik meyarları üzrə detal bölgü və real vaxt bildirişləri.

4. **Qərəzsizlik və Obyektivlik Analitikası (Fairness & Bias Analytics)**:
   - Anonim imtahan nəticələri açıldıqdan sonra sistem tələbələrin auditoriyadakı fəallıq dərəcəsi (sakit/az iştirak edən vs fəal/çox danışan) ilə obyektiv rubrik ballarını müqayisə edir.
   - Dərslərdə sakit olan lakin güclü biliyə malik tələbələrin anonim qiymətləndirmə nəticəsində qazandığı obyektiv bal artımını (`+Delta`) və halo effektinin aradan qalxmasını vizual qrafiklərlə göstərir.

5. **PWA (Progressive Web App) Quraşdırma Dəstəyi**:
   - Brauzerdə və ya mobil telefonda yuxarı paneldə yerləşən **"📲 Tətbiqi Yüklə"** düyməsi vasitəsilə kompüterə və ya telefona yerli tətbiq kimi quraşdırıla bilir (`manifest.json` və `sw.js` servisi ilə).

6. **Təhlükəsiz və İnteqrasiya Olunmuş İmtahan Vərəqi Baxışı (In-App PDF/Sheet Viewer)**:
   - Müəllimlər və tyutorlar yüklənmiş PDF, şəkil və ya rəqəmsal imtahan vərəqlərini birbaşa veb tətbiq daxilində təhlükəsiz `Blob URL`, `Authorization: Bearer <token>` başlığı, `?token=...` sorğu parametri və `blindgrade_token` HTTP kukisi ilə (`<iframe>`, `<img>`, mətn formatında) heç bir icazə xətası (401) olmadan nəzərdən keçirirlər.
   - Anonim baxış rejimi müəllimə tələbənin adını, e-poçtunu və şəxsi identifikatorunu heç bir halda sızdırmır (fayl adları `ANON-XXXX.pdf` formatında maskalanır və server tərəfindən ciddi rol yoxlanışı aparılır).
   - Qiymətləndirmə pəncərəsi daxilində həm daxili sürətli baxış (`👁️ Vərəqə Baxış`), həm də tam ekranlı vərəq pəncərəsi (`↗️ Yeni Pəncərədə Aç`) və yükləmə imkanı təmin olunur.

---

## ⚡ Sürətli Test Giriş Hesabları (Demo Accounts)

Portalın daxil olma səhifəsində 1-kliklə daxil olmaq üçün hazır nümunəvi hesablar təqdim olunur:

| Rol | Ad və Soyad / Qrup | Universitet E-poçtu | Şifrə | Şifrə Vəziyyəti | Test Təsviri |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Tələbə (Yeni)** | Murad Hüseynov (`Qrup-101`) | `telebe.yeni@univer.edu.az` | `start1234*` | ⚠️ **İlkin Şifrə (Dəyişmə tələb olunur)** | **İlk girişdə məcburi şifrə dəyişmə axınını test etmək üçün** |
| **Tələbə** | Ələkbər Sadıqov (`Qrup-101`) | `ku312313@univer.edu.az` | `elekber123499*` | ✅ Şəxsi şifrə təsdiqlənib | Qrup-101-in bütün 4 fənnini, Midterm və Final ballarını və rəyləri görür |
| **Tyutor** | Leyla Məmmədova | `tyutor@univer.edu.az` | `tyutor123*` | ✅ Şəxsi şifrə təsdiqlənib | Qrup yaradır, tələbə hesabı açır, vərəqləri anonimləşdirir və nəticələri paylayır |
| **Müəllim** | Prof. Dr. Rəşad Əliyev | `muellim@univer.edu.az` | `muellim123*` | ✅ Şəxsi şifrə təsdiqlənib | Yalnız `ANON-XXXX` kodlu vərəqləri görür və rubriklə yoxlayır |

---

## 🌐 Buludda Pulsuz Yerləşdirmə (Render.com) və Fərqli Şəbəkələrdən Giriş

Müəllimlərin, tyutorların və tələbələrin **istənilən yerdən, fərqli internet və Wi-Fi şəbəkələrindən və mobil telefonlardan** sayta daxil ola bilməsi üçün layihə Render.com platformasında "zero-config" (0 konfiqurasiya) ilə birbaşa yerləşdirilə bilir.

### Render.com-da 1-Kliklə Quraşdırma Addımları:

1. **Render Hesabına Daxil Olun**:
   - [Render.com](https://render.com) saytına daxil olub pulsuz hesab açın və ya GitHub hesabınızla birbaşa daxil olun.

2. **GitHub Repozitoriyasını Qoşun**:
   - Render idarəetmə panelində yuxarı sağ küncdəki **"New +"** düyməsinə klikləyin və **"Web Service"** seçin.
   - **`https://github.com/lkbrsadiqov91-hash/blindgrade-az`** repozitoriyasını seçin və ya GitHub hesabınızdan bağlayın.

3. **Avtomatik Konfiqurasiya**:
   - Repozitoriyadakı `render.yaml` faylı sayəsində bütün parametrlər avtomatik doldurulur:
     * **Environment**: `Python`
     * **Build Command**: `pip install -r requirements.txt`
     * **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
     * **Plan Type**: `Free`

4. **"Deploy Web Service" Düyməsini Sıxın**:
   - Təxminən 1-2 dəqiqə ərzində bulud serveri qurulacaq və sizə ictimai HTTPS linki təqdim olunacaq (məsələn: `https://blindgrade-az.onrender.com`).

5. **İstifadə**:
   - Bu linki müəllimlər, tyutorlar və tələbələrlə paylaşın. Hər kəs öz fərdi internetindən daxil ola və brauzerdəki **"📲 Tətbiqi Yüklə"** düyməsi ilə tətbiqi telefon və ya kompüterinə yerli proqram kimi yükləyə bilər.

---

## 🚀 Yerli Kompüterdə İşə Salmaq (Lokal)

### Tələblər:
- Python 3.10 və ya daha yüksək versiya
- Asılılıqlar: `pip install -r requirements.txt`

### Başlatma Əmri:
```bash
# Layihə qovluğuna keçid
cd blindgrade-az

# Veb serveri başlatmaq (FastAPI + Uvicorn)
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```
Brauzerinizdə daxil olun: **`http://127.0.0.1:8000`**

---

## 🧪 Avtomatlaşdırılmış Testlərin İcrası

Layihədə şifrələmə, anonimlik, məlumatların izolyasiyası, qrup idarəetməsi, ilkin şifrə dəyişməsi, təhlükəsiz vərəq baxışı və rubrik iş axınını yoxlayan 14 avtomatlaşdırılmış test mövcuddur:

```bash
# Python sintaksis yoxlaması
python -m py_compile config.py auth.py anonymizer.py database.py main.py tests/test_blindgrade.py

# Bütün vahid və inteqrasiya testlərini icra etmək
python -m unittest discover -s tests -v
```

---

## 📁 Layihə Strukturu

```text
blindgrade-az/
├── render.yaml               # Render.com bulud yerləşdirmə konfiqurasiyası
├── requirements.txt          # Python paket asılılıqları
├── config.py                 # Konfiqurasiya, PORT mühit dəyişəni, yollar, rollar və statuslar
├── auth.py                   # PBKDF2 parol şifrələnməsi, HMAC tokenlər və icazə asılılıqları
├── anonymizer.py             # ANON-XXXX generasiyası, müəllim maskalama və qərəzsizlik analitikası
├── database.py               # SQLite verilənlər bazası, qruplar, fənlər, tələbə hesabları və seed məlumatları
├── main.py                   # FastAPI REST API servisləri, ilkin şifrə dəyişmə və PWA marşrutları
├── static/
│   ├── index.html            # Azərbaycan dilində Blackboard tipli qrup və tələbə portalı
│   ├── styles.css            # Müasir akademik LMS stilləri, responsiv cədvəllər və analitika qrafikləri
│   ├── app.js                # SPA məntiqi, məcburi şifrə dəyişmə modalı, qrup idarəsi, rubrik kalkulyatoru
│   ├── manifest.json         # PWA tətbiq manifesti
│   ├── sw.js                 # Service Worker oflayn keşləmə
│   └── icons/                # 192x192 və 512x512 ölçülü tətbiq ikonları
├── tests/
│   └── test_blindgrade.py    # Şifrələmə, qruplar, ilk giriş şifrə dəyişməsi və imtahan iş axını testləri
├── .gitignore                # Keş, verilənlər bazası və müvəqqəti faylların inkar edilməsi
└── README.md                 # Layihə sənədləşməsi və istifadəçi bələdçisi
```

---

## 🔒 Təhlükəsizlik və Məxfilik Qaydaları

- **Anonim Kodların Mühafizəsi**: Tələbə adı və ya identifikatoru heç bir halda müəllim interfeysinə və ya API cavablarına sızmır.
- **Şəxsi Giriş**: Heç bir tələbə başqa tələbənin fənn və ya imtahan balını oxuya bilməz.
- **Məcburi Şifrə Dəyişməsi**: Tyutorun verdiyi ilkin şifrə ilə daxil olan istifadəçi öz daimi şifrəsini təyin etmədən şəxsi kabinetə buraxılmır.
- **İcazəsiz Sorğular**: İcazəsi olmayan rolların və ya anonim istifadəçilərin API sorğuları `401 Unauthorized` və ya `403 Forbidden` status kodu ilə rədd edilir.
