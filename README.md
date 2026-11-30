# Qarabağ Universiteti - BlindGrade AZ: Universitet Qrup Tədris, Anonim Rubrik Qiymətləndirmə, Blackboard Fənn Bölmələri və Şəxsi Tələbə Portalı

**BlindGrade AZ** Qarabağ Universiteti üçün xüsusi olaraq uyğunlaşdırılmış çoxrollu imtahan, tələbə qrupları, Blackboard tipli fənn bölmələri, anonim imtahan yoxlaması və akademik nəticə idarəetmə portalıdır. Sistem tədris prosesini qruplar və fənlər üzrə təşkil edir, tələbələrə tyutor tərəfindən ilkin şifrəli hesablar təyin edir (ilk girişdə məcburi şifrə dəyişməsi ilə), çoxsəhifəli imtahan vərəqlərini (şəkillər və PDF) avtomatik vahid PDF-ə birləşdirir, unikal kriptoqrafik anonim kodlarla (**ANON-XXXX**) şifrələyir, çəkili rubrik meyarları üzrə obyektiv qiymətləndirir və tyutor təsdiqindən sonra nəticələri hər bir tələbənin şəxsi kabinetinə və bildiriş qutusuna çatdırır.

---

## 🌟 Əsas Xüsusiyyətlər

1. **Qarabağ Universiteti Brendinqi və Rəsmi Loqosu**:
   - Veb tətbiqin yuxarı naviqasiya panelində, giriş səhifəsində, PWA quraşdırma nişanlarında (`icon-192.png`, `icon-512.png`) və `manifest.json` faylında rəsmi **Qarabağ Universiteti** gerbi və emblemi əks olunmuşdur.

2. **Çoxsəhifəli Şəkil-PDF İmtahan Vərəqi Quraşdırıcısı (Multi-Page Image-to-PDF Builder)**:
   - Tələbələrin imtahan vərəqləri tələbədən asılı olaraq fərqli sayda səhifələrdən ibarət ola bilər (məsələn, standart 6 səhifə və ya əlavə vərəqlərlə 9+ səhifə).
   - Tyutor hər bir səhifənin şəklini (`.png`, `.jpg`, `.jpeg`, `.webp`) və ya mövcud `.pdf` faylını yükləyir, səhifələrin ardıcıllığını (yuxarı/aşağı) tənzimləyir və ümumi səhifə sayını təyin edir.
   - Backend tərəfində `pdf_builder.py` vasitəsilə bütün səhifələr avtomatik olaraq vahid keyfiyyətli `.pdf` faylına yığılır və birbaşa tələbənin anonim işinə (`ANON-XXXX`) əlavə olunur.
   - `pdf_builder.py` həm `Pillow` kitabxanası ilə, həm də xarici asılılıq olmadıqda saf Python (pure-Python JPEG SOF ölçü oxuyucusu və PDF 1.4 obyekt generatoru) ilə etibarlı şəkildə işləyir.

3. **Tətbiqdaxili İnteqrasiya Olunmuş Vərəq və Material Baxışı (In-App Viewer)**:
   - Müəllimlər, tyutorlar və tələbələr yüklənmiş və ya formalaşdırılmış imtahan vərəqlərini və dərs materiallarını birbaşa tətbiq daxilində nəzərdən keçirirlər.
   - Sorğular `Authorization: Bearer <token>`, `?token=...` və ya `blindgrade_token` kukisi ilə təsdiqlənir və brauzerdə `Blob URL` obyekti yaradılaraq heç bir icazə xətası (`401 Unauthorized`) olmadan göstərilir.
   - Word (`.docx`, `.doc`), PowerPoint (`.pptx`, `.ppt`), PDF, şəkillər və videolar üçün rahat daxili pleyer, iframe və endirmə mexanizmləri təmin edilmişdir.

4. **Blackboard Fənn Bölmələri (Course Sections)**:
   - Hər bir fənn üçün 4 əsas Blackboard tipli bölmə mövcuddur:
     * 📘 **Sillabus**: Fənn proqramı, qiymətləndirmə faizləri, tədris planı və rəsmi sənədlər.
     * 📚 **Dərslər**: Mühazirə və məşğələ materialları, təqdimatlar (`.pptx`), qeydlər (`.docx`), video dərslər və veb resurslar.
     * 📝 **Tapşırıqlar**: Həftəlik laboratoriya işləri, praktiki tapşırıqlar, təlimatlar və son təhvil tarixləri.
     * ⏱️ **Qayıb Limiti və Davamiyyət**: Fənn üzrə ümumi saat, icazə verilən qayıb limiti və tələbənin faktiki buraxdığı dərs saatları.
   - Müəllim və tyutor yeni materiallar yükləyə, kateqoriyalara ayıra və silə bilər; tələbələr isə şəxsi kabinetlərində öz fənlərinin bütün materiallarını və davamiyyət statusunu canlı izləyir.

5. **Avtomatlaşdırılmış Qayıb Limiti Xəbərdarlığı və Bildirişlər**:
   - Tələbənin buraxdığı saatlar icazə verilən limitin **75%-nə** çatdıqda sistem avtomatik olaraq **Sarı Xəbərdarlıq** bildirişi yaradır (məs: *"Qayıb limiti xəbərdarlığı: Siz artıq icazə verilən limitin 75%-nə çatmısınız"*).
   - Buraxılmış saatlar limiti aşdıqda (**100% və ya daha çox**) sistem **Qırmızı Kritik Xəbərdarlıq** bildirişi göndərir (məs: *"Qayıb limiti aşıldı! İmtahana buraxılmama riski mövcuddur"*).
   - Təkrar spam bildirişlərin qarşısını almaq üçün tələbənin eyni fənn üzrə eyni hədd xəbərdarlığı yalnız status dəyişdikdə çatdırılır.

6. **Qrup Tədris İdarəetməsi və Şəxsi Hesablar**:
   - **Tələbə Qrupları**: Tyutor akademik qruplar yaradır (məs: `Qrup-101`, `Qrup-202`) və fənləri təyin edir (*Alqoritmlər*, *Riyazi Analiz*, *Verilənlər Bazası*).
   - **İlkin Şifrə və İlk Girişdə Məcburi Şifrə Dəyişməsi**: Tyutor tələbələr üçün şəxsi e-poçt hesabı və ilkin şifrə təyin edir (`must_change_password = True`). Tələbə ilk dəfə daxil olduqda şifrə dəyişmə pəncərəsi açılır və yeni daimi şifrə təyin edilmədən digər səhifələrə icazə verilmir.

7. **Tam Universitet İmtahan və Anonim Rubrik İş Axını**:
   - **Müəllim**: Yalnız ona təyin edilmiş anonim imtahan vərəqlərini (`ANON-XXXX`) görür; tələbələrin şəxsi məlumatları tam gizlədilir. Çəkili rubriklər (Alqoritm məntiqi, Mürəkkəblik, Kod səliqəsi) üzrə ballar verir və rəy yazır.
   - **Tyutor**: Anonimləşdirilmiş vərəqləri paylayır, yoxlama bitdikdən sonra nəticələri açır və tələbələrə çatdırır.
   - **Tələbə**: Yalnız öz qrupunun fənlərini, **Midterm** və **Final** ballarını, rubrik təhlilini, müəllim rəyini və fənn materiallarını görür.

8. **Qərəzsizlik və Obyektivlik Analitikası (Fairness & Bias Analytics)**:
   - Anonim imtahan nəticələri açıldıqdan sonra sistem tələbələrin auditoriyadakı fəallıq dərəcəsi (sakit vs fəal) ilə obyektiv rubrik ballarını müqayisə edir və halo effektinin aradan qalxmasını vizual qrafiklərlə nümayiş etdirir.

9. **PWA (Progressive Web App) Dəstəyi**:
   - Tətbiq həm kompüterlərdə, həm də mobil cihazlarda yerli proqram kimi bir kliklə quraşdırıla bilir (`manifest.json` və `sw.js`).

---

## ⚡ Sürətli Test Giriş Hesabları (Demo Accounts)

Sistemdə hazır konfiqurasiya edilmiş nümunəvi hesablar:

| Rol | Ad və Soyad / Qrup | Universitet E-poçtu | Şifrə | Şifrə Vəziyyəti | Test Təsviri |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Tələbə (Yeni)** | Murad Hüseynov (`Qrup-101`) | `telebe.yeni@univer.edu.az` | `start1234*` | ⚠️ **İlkin Şifrə (Dəyişmə tələb olunur)** | **İlk girişdə məcburi şifrə dəyişmə axınını test etmək üçün** |
| **Tələbə** | Ələkbər Sadıqov (`Qrup-101`) | `ku312313@univer.edu.az` | `elekber123499*` | ✅ Şəxsi şifrə təsdiqlənib | Qrup-101-in bütün fənlərini, Blackboard materiallarını, davamiyyətini, Midterm və Final ballarını görür |
| **Tyutor** | Leyla Məmmədova | `tyutor@univer.edu.az` | `tyutor123*` | ✅ Şəxsi şifrə təsdiqlənib | Qrup yaradır, tələbə hesabı açır, çoxsəhifəli vərəqləri yükləyir, anonimləşdirir və nəticələri paylayır |
| **Müəllim** | Prof. Dr. Rəşad Əliyev | `muellim@univer.edu.az` | `muellim123*` | ✅ Şəxsi şifrə təsdiqlənib | Yalnız `ANON-XXXX` kodlu vərəqləri görür, rubriklə yoxlayır, fənn materialları və davamiyyəti idarə edir |

---

## 🌐 Buludda Pulsuz Yerləşdirmə (Render.com)

Layihə Render.com platformasında "zero-config" ilə dərhal yerləşdirilə bilir:

1. [Render.com](https://render.com) saytına daxil olun.
2. **New +** -> **Web Service** seçin və **`https://github.com/lkbrsadiqov91-hash/blindgrade-az`** repozitoriyasını qoşun.
3. Repozitoriyadakı `render.yaml` faylı vasitəsilə bütün tənzimləmələr avtomatik tətbiq olunur (`Python`, `pip install -r requirements.txt`, `uvicorn main:app --host 0.0.0.0 --port $PORT`).
4. **Deploy Web Service** düyməsini sıxın. 1-2 dəqiqə ərzində ictimai HTTPS linki hazır olacaq.

---

## 🚀 Yerli Kompüterdə İşə Salmaq (Lokal)

### Tələblər:
- Python 3.10 və ya daha yüksək versiya
- Asılılıqların quraşdırılması:
  ```bash
  pip install -r requirements.txt
  ```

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

Layihədə çoxsəhifəli PDF builder, Blackboard fənn bölmələri, qayıb limit bildirişləri, anonimlik, məcburi ilkin şifrə dəyişməsi, təhlükəsiz vərəq baxışı və rubrik iş axınını yoxlayan **20 vahid və inteqrasiya testi** mövcuddur:

```bash
# Python sintaksis və kompilyasiya yoxlaması
python -m py_compile config.py auth.py anonymizer.py pdf_builder.py database.py main.py tests/test_blindgrade.py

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
├── auth.py                   # PBKDF2 parol şifrələnməsi, HMAC tokenlər və çoxmənbəli icazə yoxlanışı
├── anonymizer.py             # ANON-XXXX generasiyası, müəllim maskalama və qərəzsizlik analitikası
├── pdf_builder.py            # Çoxsəhifəli şəkillərdən avtomatik PDF yığıcısı (Pillow + Pure Python fallback)
├── database.py               # SQLite verilənlər bazası, fənn bölmələri, davamiyyət, qruplar və seed məlumatları
├── main.py                   # FastAPI REST API servisləri, çoxsəhifəli yükləmələr, Blackboard bölmələri və PWA
├── static/
│   ├── index.html            # Azərbaycan dilində Qarabağ Universiteti Blackboard LMS portalı
│   ├── styles.css            # Müasir akademik stillər, fənn bölmələri, çoxsəhifəli yükləyici və analitika
│   ├── app.js                # SPA məntiqi, çoxsəhifəli vərəq quraşdırıcı, davamiyyət idarəsi, rubrik kalkulyatoru
│   ├── karabakh_uni_logo.svg # Qarabağ Universiteti rəsmi gerbi və emblemi
│   ├── manifest.json         # PWA tətbiq manifesti
│   ├── sw.js                 # Service Worker oflayn keşləmə
│   └── icons/                # 192x192 və 512x512 ölçülü Qarabağ Universiteti tətbiq ikonları
├── tests/
│   └── test_blindgrade.py    # 20 ədəd avtomatlaşdırılmış vahid və inteqrasiya testi
├── uploads/
│   ├── samples/              # Nümunəvi sillabus, mühazirə (PPTX), laboratoriya (DOCX) və vərəqlər
│   └── courses/              # Fənn bölmələri üzrə yüklənən sənəd və materiallar
├── .gitignore                # Keş, verilənlər bazası və müvəqqəti faylların inkar edilməsi
└── README.md                 # Layihə sənədləşməsi və istifadəçi bələdçisi (Azərbaycan dilində)
```

---

## 🔒 Təhlükəsizlik və Məxfilik Qaydaları

- **Anonim Kodların Mühafizəsi**: Tələbənin şəxsi adı və ya kodu müəllim interfeysinə və ya API cavablarına heç bir halda sızdırılmır.
- **İnteqrasiya Olunmuş Təhlükəsizlik**: Bütün sənəd və imtahan vərəqləri yalnız səlahiyyətli istifadəçilərə `Bearer` tokeni və ya sessiya kukisi ilə çatdırılır.
- **Məcburi Şifrə Dəyişməsi**: Tyutorun verdiyi ilkin şifrə ilə daxil olan istifadəçi öz daimi şifrəsini təyin etmədən təhsil kabinetinə buraxılmır.
- **Spamsız Davamiyyət Bildirişləri**: Qayıb limitləri dərəcəsinə görə avtomatik qeydə alınır və təkrar bildiriş axını yaradılmır.
