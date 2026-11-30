# BlindGrade AZ - Universitet Anonim Rubrik Qiymətləndirmə və Şəxsi Tələbə Portalı

**BlindGrade AZ** universitetlər üçün hazırlanmış çoxrollu imtahan, anonim yoxlama və nəticə idarəetmə portalıdır (Blackboard və Canvas rahatlığında). Sistem müəllimin subyektiv tələbə rəyini, auditoriya davranışından asılılığı və halo effektini tamamilə aradan qaldırmaq üçün tələbə işlərini unikal kriptoqrafik anonim kodlarla (**ANON-XXXX**) şifrələyir, çəkili rubrik meyarları üzrə obyektiv qiymətləndirir və tyutor təsdiqindən sonra nəticələri hər bir tələbənin şəxsi kabinetinə və bildiriş qutusuna çatdırır.

---

## 🌟 Əsas Xüsusiyyətlər

1. **Şəxsi Hesablar və Ciddi Giriş İzolyasiyası (E-poçt + Parol)**:
   - Hər bir **Tyutor**, **Müəllim** və **Tələbə** öz şəxsi e-poçt və şifrəsi ilə (`hashlib.pbkdf2_hmac` və `salted sha256` şifrələməsi) daxil olur.
   - **Tələbə** yalnız öz şəxsi kabinetini, fənlərini, **Midterm** və **Final** ballarını, rubrik təhlilini və bildirişlərini görür; heç vaxt digər tələbənin məlumatını və ya anonim kodlarını görə bilməz.
   - **Müəllim** yalnız ona təyin edilmiş anonim imtahan vərəqlərini görür; tələbələrin adları, soyadları və e-poçtları müəllimdən tamamilə gizlədilir.
   - **Tyutor** imtahan prosesini koordinasiya edir, vərəqləri yükləyir, anonim kodlar təyin edir, yoxlama bitdikdən sonra nəticələri açır və tələbələrə çatdırır.

2. **Tam Universitet İmtahan İş Axını**:
   - **Tyutor Kabineti**: Fənn və imtahan (**Midterm** və ya **Final**) yaradılması, tələbə vərəqlərinin (.pdf / şəkil) yüklənməsi, unikal `ANON-XXXX` kodunun generasiyası, müəllimin növbəsinə göndərilməsi və sonda "Aç və Tələbələrə Çatdır" əməliyyatı.
   - **Müəllim Kabineti**: Anonim vərəqlərin nəzərdən keçirilməsi, çəkili rubrik meyarları (məs: Alqoritm məntiqi, Kod strukturu, Big-O mürəkkəbliyi) üzrə balların təyini, rəy yazılması və təsdiqlənməsi.
   - **Tələbə Kabineti**: Fərdi fənn kartları, **Midterm** və **Final** imtahanları üzrə toplanmış ballar, rubrik meyarları üzrə detal bölgü və real vaxt bildirişləri.

3. **Qərəzsizlik və Obyektivlik Analitikası (Fairness & Bias Analytics)**:
   - Anonim imtahan nəticələri açıldıqdan sonra sistem tələbələrin auditoriyadakı fəallıq dərəcəsi (sakit/az iştirak edən vs fəal/çox danışan) ilə obyektiv rubrik ballarını müqayisə edir.
   - Dərslərdə sakit olan lakin güclü biliyə malik tələbələrin anonim qiymətləndirmə nəticəsində qazandığı obyektiv bal artımını (`+Delta`) və halo effektinin aradan qalxmasını vizual qrafiklərlə göstərir.

4. **PWA (Progressive Web App) Quraşdırma Dəstəyi**:
   - Brauzerdə və ya mobil telefonda yuxarı paneldə yerləşən **"📲 Tətbiqi Yüklə"** düyməsi vasitəsilə kompüterə və ya telefona yerli tətbiq kimi quraşdırıla bilir (`manifest.json` və `sw.js` servisi ilə).

---

## ⚡ Sürətli Test Giriş Hesabları (Demo Accounts)

Portalın daxil olma səhifəsində 1-kliklə daxil olmaq üçün hazır nümunəvi hesablar təqdim olunur:

| Rol | Ad və Soyad | Universitet E-poçtu | Şifrə | Təsvir |
| :--- | :--- | :--- | :--- | :--- |
| **Tyutor** | Leyla Məmmədova | `tyutor@univer.edu.az` | `tyutor123*` | İmtahan koordinatoru, vərəqləri anonimləşdirir və nəticələri paylayır |
| **Müəllim** | Prof. Dr. Rəşad Əliyev | `muellim@univer.edu.az` | `muellim123*` | Yalnız `ANON-XXXX` kodlu vərəqləri görür və rubriklə yoxlayır |
| **Tələbə** | Ələkbər Sadıqov | `ku312313@univer.edu.az` | `elekber123499*` | Şəxsi kabinetində Midterm və Final ballarını və rəyləri görür |
| **Tələbə 2** | Aytac Həsənova | `aytac.h@univer.edu.az` | `telebe123*` | Digər tələbənin fərdi kabineti (məxfilik izolyasiyası) |

---

## 🚀 Quraşdırma və Başlatma

### Tələblər:
- Python 3.10 və ya daha yüksək versiya
- `fastapi`, `uvicorn`, `pydantic`

### Layihəni İşə Salmaq:
```bash
# Layihə qovluğuna keçid
cd blindgrade-az

# Veb serveri başlatmaq (FastAPI + Uvicorn)
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```
Brauzerinizdə daxil olun: **`http://127.0.0.1:8000`**

---

## 🧪 Avtomatlaşdırılmış Testlərin İcrası

Layihədə şifrələmə, anonimlik, məlumatların izolyasiyası, rubrik hesabı və iş axınını yoxlayan tam test dəsti mövcuddur:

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
├── config.py                 # Konfiqurasiya, yollar, rollar və Azərbaycan dilində statuslar
├── auth.py                   # PBKDF2 parol şifrələnməsi, HMAC tokenlər və rol yoxlanışı
├── anonymizer.py             # ANON-XXXX generasiyası, müəllim maskalama və qərəzsizlik analitikası
├── database.py               # SQLite verilənlər bazası, cədvəllər, iş axını və ilkin seed məlumatları
├── main.py                   # FastAPI REST API servisləri, fayl yükləmə və PWA marşrutları
├── static/
│   ├── index.html            # Azərbaycan dilində tam veb portal interfeysi
│   ├── styles.css            # Blackboard estetikası, responsiv kartlar və analitika qrafikləri
│   ├── app.js                # SPA məntiqi, PWA quraşdırma hadisələri, rubrik kalkulyatoru
│   ├── manifest.json         # PWA tətbiq manifesti
│   ├── sw.js                 # Service Worker oflayn keşləmə
│   └── icons/                # 192x192 və 512x512 ölçülü tətbiq ikonları
├── tests/
│   └── test_blindgrade.py    # Şifrələmə, icazə və tam universitet imtahan iş axını testləri
├── .gitignore                # Keş, mühit və müvəqqəti faylların inkar edilməsi
└── README.md                 # Azərbaycan dilində layihə sənədləşməsi
```

---

## 🔒 Təhlükəsizlik və Məxfilik Qaydaları

- **Anonim Kodların Mühafizəsi**: Tələbə adı və ya identifikatoru heç bir halda müəllim interfeysinə və ya API cavablarına sızmır.
- **Şəxsi Giriş**: Heç bir tələbə başqa tələbənin fənn və ya imtahan balını oxuya bilməz.
- **İcazəsiz Sorğular**: İcazəsi olmayan rolların və ya anonim istifadəçilərin API sorğuları `401 Unauthorized` və ya `403 Forbidden` status kodu ilə rədd edilir.
