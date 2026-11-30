/**
 * BlindGrade AZ - Universitet Anonim Rubrik Qiymətləndirmə və Qrup Tədris Portalı
 * Əsas Frontend Tətbiqi (SPA)
 */

class BlindGradeApp {
  constructor() {
    this.token = localStorage.getItem("blindgrade_token") || null;
    this.currentUser = null;
    this.mustChangePassword = false;
    this.deferredPrompt = null;
    this.selectedExamId = null;
    this.selectedGroupId = null;
    this.currentRubricCriteria = [];
    this.currentSubmissionPreviewUrl = null;
    this.currentSubmissionId = null;
    this.currentSubmissionFileName = null;
    this.currentSubmissionAnonCode = null;
    this.activeBlobUrl = null;
    this.inlineBlobUrl = null;
    this.uploadMode = "single";
    this.multiPageFiles = [];
    this.currentCourseSectionsData = null;
    this.activeBlackboardTab = "syllabus";

    this.init();
  }

  async init() {
    this.setupPwa();
    this.loadDemoAccounts();

    if (this.token) {
      const valid = await this.verifySession();
      if (!valid) {
        this.showAuthView();
      }
    } else {
      this.showAuthView();
    }
  }

  // ---------------- PWA SETUP ----------------
  setupPwa() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch((err) => {
        console.warn("ServiceWorker registration error:", err);
      });
    }

    window.addEventListener("beforeinstallprompt", (e) => {
      e.preventDefault();
      this.deferredPrompt = e;
      const installBtn = document.getElementById("pwaInstallBtn");
      if (installBtn) installBtn.style.display = "inline-flex";
    });

    window.addEventListener("appinstalled", () => {
      this.deferredPrompt = null;
      const installBtn = document.getElementById("pwaInstallBtn");
      if (installBtn) installBtn.style.display = "none";
      this.showToast("Tətbiq uğurla cihazınıza quraşdırıldı!", "success");
    });
  }

  async triggerPwaInstall() {
    if (this.deferredPrompt) {
      this.deferredPrompt.prompt();
      const { outcome } = await this.deferredPrompt.userChoice;
      if (outcome === "accepted") {
        this.showToast("Quraşdırma qəbul edildi.", "success");
      }
      this.deferredPrompt = null;
      document.getElementById("pwaInstallBtn").style.display = "none";
    } else {
      this.showToast("Tətbiqi brauzerinizin menyusundan 'Əsas ekrana əlavə et' seçərək yükləyə bilərsiniz.", "info");
    }
  }

  // ---------------- AUTHENTICATION & SESSIONS ----------------
  async fetchWithAuth(url, options = {}) {
    const headers = options.headers || {};
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }
    const response = await fetch(url, { ...options, headers });
    if (response.status === 401) {
      this.showToast("Sessiyanızın müddəti bitib. Zəhmət olmasa yenidən daxil olun.", "error");
      this.logout();
      throw new Error("Unauthorized");
    }
    return response;
  }

  async verifySession() {
    try {
      const res = await this.fetchWithAuth("/api/auth/me");
      if (!res.ok) return false;
      const data = await res.json();
      this.currentUser = data.user;
      this.mustChangePassword = data.must_change_password || false;

      this.renderHeader();

      if (this.mustChangePassword) {
        this.openFirstLoginModal();
      } else {
        this.activateCabinet(this.currentUser.role);
      }

      this.loadNotifications();
      return true;
    } catch {
      return false;
    }
  }

  async loadDemoAccounts() {
    try {
      const res = await fetch("/api/demo-accounts");
      const accounts = await res.json();
      const grid = document.getElementById("demoAccountsGrid");
      if (!grid) return;

      grid.innerHTML = accounts.map(acc => `
        <div class="demo-card" onclick="app.quickLogin('${acc.email}', '${acc.password}')">
          <span class="role-pill role-${acc.role} demo-card-role">${acc.role_title_az}</span>
          <div class="demo-card-name">${acc.name}</div>
          <div class="demo-card-email">${acc.email}</div>
          <div style="font-size: 0.75rem; color: #0284c7; font-weight: 600; margin-top: 0.2rem;">Şifrə: ${acc.password}</div>
          <div class="demo-card-desc">${acc.description_az}</div>
          <button type="button" class="btn btn-sm btn-primary" style="margin-top: 0.6rem; width: 100%;">
            ⚡ 1-Kliklə Giriş
          </button>
        </div>
      `).join("");
    } catch (e) {
      console.error("Demo hesablar yüklənmədi:", e);
    }
  }

  quickLogin(email, password) {
    document.getElementById("loginEmail").value = email;
    document.getElementById("loginPassword").value = password;
    this.switchAuthTab("login");
    this.handleLogin(new Event("submit"));
  }

  switchAuthTab(tab) {
    const loginForm = document.getElementById("loginForm");
    const regForm = document.getElementById("registerForm");
    const tabLogin = document.getElementById("tabLoginBtn");
    const tabReg = document.getElementById("tabRegisterBtn");

    if (tab === "login") {
      loginForm.style.display = "block";
      regForm.style.display = "none";
      tabLogin.classList.add("active");
      tabReg.classList.remove("active");
    } else {
      loginForm.style.display = "none";
      regForm.style.display = "block";
      tabLogin.classList.remove("active");
      tabReg.classList.add("active");
    }
  }

  async handleLogin(event) {
    if (event && event.preventDefault) event.preventDefault();
    const email = document.getElementById("loginEmail").value.trim();
    const password = document.getElementById("loginPassword").value;

    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });

      const data = await res.json();
      if (!res.ok) {
        this.showToast(data.detail || "Giriş zamanı xəta baş verdi.", "error");
        return;
      }

      this.token = data.token;
      localStorage.setItem("blindgrade_token", this.token);
      this.currentUser = data.user;
      this.mustChangePassword = data.must_change_password || false;

      this.renderHeader();
      this.loadNotifications();

      if (this.mustChangePassword) {
        this.showToast("İlk girişiniz qeydə alındı. Zəhmət olmasa yeni şəxsi şifrənizi təyin edin.", "info");
        this.openFirstLoginModal();
      } else {
        this.showToast(`Xoş gəlmisiniz, ${data.user.full_name}!`, "success");
        this.activateCabinet(data.user.role);
      }
    } catch (err) {
      this.showToast("Serverlə əlaqə qurularkən xəta baş verdi.", "error");
    }
  }

  openFirstLoginModal() {
    document.getElementById("firstLoginPasswordModal").classList.add("active");
  }

  async handleChangeInitialPassword(event) {
    event.preventDefault();
    const new_password = document.getElementById("newPasswordInput").value;
    const confirm_password = document.getElementById("confirmPasswordInput").value;

    if (new_password !== confirm_password) {
      this.showToast("Daxil edilən şifrələr eyni deyil.", "error");
      return;
    }

    try {
      const res = await this.fetchWithAuth("/api/auth/change-initial-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ new_password, confirm_password })
      });

      const data = await res.json();
      if (res.ok) {
        this.mustChangePassword = false;
        this.currentUser = data.user;
        document.getElementById("firstLoginPasswordModal").classList.remove("active");
        this.showToast(data.message, "success");
        this.activateCabinet(this.currentUser.role);
      } else {
        this.showToast(data.detail || "Şifrə dəyişdirilə bilmədi.", "error");
      }
    } catch {
      this.showToast("Xəta baş verdi.", "error");
    }
  }

  async handleRegister(event) {
    event.preventDefault();
    const full_name = document.getElementById("regFullName").value.trim();
    const email = document.getElementById("regEmail").value.trim();
    const password = document.getElementById("regPassword").value;
    const role = document.getElementById("regRole").value;
    const department = document.getElementById("regDept").value.trim();

    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ full_name, email, password, role, department }),
      });

      const data = await res.json();
      if (!res.ok) {
        this.showToast(data.detail || "Qeydiyyat zamanı xəta baş verdi.", "error");
        return;
      }

      this.token = data.token;
      localStorage.setItem("blindgrade_token", this.token);
      this.currentUser = data.user;
      this.showToast(`Qeydiyyat tamamlandı. Xoş gəlmisiniz, ${data.user.full_name}!`, "success");

      this.renderHeader();
      this.activateCabinet(data.user.role);
      this.loadNotifications();
    } catch (err) {
      this.showToast("Qeydiyyat sorğusu göndərilərkən xəta baş verdi.", "error");
    }
  }

  logout() {
    this.token = null;
    this.currentUser = null;
    this.mustChangePassword = false;
    localStorage.removeItem("blindgrade_token");
    this.showAuthView();
    this.showToast("Sistemdən çıxış edildi.", "info");
  }

  showAuthView() {
    document.getElementById("authView").style.display = "block";
    document.getElementById("tutorCabinet").style.display = "none";
    document.getElementById("teacherCabinet").style.display = "none";
    document.getElementById("studentCabinet").style.display = "none";
    document.getElementById("userHeaderSection").style.display = "none";
    document.getElementById("notifBellBtn").style.display = "none";
  }

  renderHeader() {
    document.getElementById("authView").style.display = "none";
    document.getElementById("userHeaderSection").style.display = "flex";
    document.getElementById("notifBellBtn").style.display = "flex";

    const nameEl = document.getElementById("headerUserName");
    const roleEl = document.getElementById("headerRoleBadge");

    nameEl.textContent = this.currentUser.full_name;

    const roleMap = {
      tutor: "Tyutor",
      teacher: "Müəllim",
      student: "Tələbə"
    };
    roleEl.textContent = roleMap[this.currentUser.role] || this.currentUser.role;
    roleEl.className = `role-pill role-${this.currentUser.role}`;
  }

  activateCabinet(role) {
    if (this.mustChangePassword) {
      this.openFirstLoginModal();
      return;
    }

    document.getElementById("tutorCabinet").style.display = (role === "tutor") ? "block" : "none";
    document.getElementById("teacherCabinet").style.display = (role === "teacher") ? "block" : "none";
    document.getElementById("studentCabinet").style.display = (role === "student") ? "block" : "none";

    if (role === "tutor") {
      this.loadTutorDashboard();
    } else if (role === "teacher") {
      this.loadTeacherQueue();
    } else if (role === "student") {
      this.loadStudentGrades();
    }
  }

  navigateHome() {
    if (this.currentUser) {
      this.activateCabinet(this.currentUser.role);
    } else {
      this.showAuthView();
    }
  }

  // ---------------- NOTIFICATIONS ----------------
  async loadNotifications() {
    if (!this.token) return;
    try {
      const res = await this.fetchWithAuth("/api/notifications");
      if (!res.ok) return;
      const notifications = await res.json();

      const unread = notifications.filter(n => !n.is_read);
      const countBadge = document.getElementById("notifCountBadge");
      if (unread.length > 0) {
        countBadge.textContent = unread.length;
        countBadge.style.display = "inline-block";
      } else {
        countBadge.style.display = "none";
      }

      const listEl = document.getElementById("notifList");
      if (notifications.length === 0) {
        listEl.innerHTML = `<div style="padding: 1.5rem; text-align: center; color: var(--slate-400); font-size: 0.85rem;">Heç bir bildiriş yoxdur.</div>`;
        return;
      }

      listEl.innerHTML = notifications.map(n => `
        <div class="notif-item ${n.is_read ? '' : 'unread'}" onclick="app.markNotificationRead(${n.id})">
          <div class="notif-item-title">${n.title}</div>
          <div class="notif-item-msg">${n.message}</div>
          <div class="notif-item-time">${new Date(n.created_at).toLocaleString("az-AZ")}</div>
        </div>
      `).join("");
    } catch (e) {
      console.warn("Bildirişləri yükləmək mümkün olmadı:", e);
    }
  }

  toggleNotifications() {
    const dropdown = document.getElementById("notifDropdown");
    dropdown.classList.toggle("active");
  }

  async markNotificationRead(id) {
    try {
      await this.fetchWithAuth(`/api/notifications/${id}/read`, { method: "POST" });
      this.loadNotifications();
    } catch {}
  }

  async markAllNotificationsRead() {
    try {
      await this.fetchWithAuth("/api/notifications/read-all", { method: "POST" });
      this.loadNotifications();
      this.showToast("Bütün bildirişlər oxunmuş qeyd edildi.", "info");
    } catch {}
  }

  // ---------------- TYUTOR SUB-TABS & WORKFLOW ----------------
  switchTutorTab(tab) {
    const examsTabBtn = document.getElementById("tabTutorExamsBtn");
    const groupsTabBtn = document.getElementById("tabTutorGroupsBtn");
    const examsSubView = document.getElementById("tutorExamsSubView");
    const groupsSubView = document.getElementById("tutorGroupsSubView");

    if (tab === "exams") {
      examsTabBtn.classList.add("active");
      groupsTabBtn.classList.remove("active");
      examsSubView.style.display = "block";
      groupsSubView.style.display = "none";
      this.loadTutorDashboard();
    } else {
      examsTabBtn.classList.remove("active");
      groupsTabBtn.classList.add("active");
      examsSubView.style.display = "none";
      groupsSubView.style.display = "block";
      this.loadTutorGroups();
    }
  }

  async loadTutorDashboard() {
    try {
      const [coursesRes, examsRes] = await Promise.all([
        this.fetchWithAuth("/api/courses"),
        this.fetchWithAuth("/api/exams")
      ]);

      const courses = await coursesRes.json();
      const exams = await examsRes.json();

      document.getElementById("tutorCourseCount").textContent = courses.length;
      document.getElementById("tutorExamCount").textContent = exams.length;

      let gradedCount = 0;
      let distributedCount = 0;
      exams.forEach(e => {
        gradedCount += (e.graded_count || 0);
        if (e.status === "revealed_and_distributed") distributedCount++;
      });

      document.getElementById("tutorGradedCount").textContent = gradedCount;
      document.getElementById("tutorDistributedCount").textContent = distributedCount;

      this.renderTutorExams(exams);
    } catch (e) {
      console.error("Tyutor məlumatları yüklənə bilmədi:", e);
    }
  }

  renderTutorExams(exams) {
    const grid = document.getElementById("tutorExamsGrid");
    if (!grid) return;

    if (exams.length === 0) {
      grid.innerHTML = `<div style="grid-column: 1/-1; text-align: center; padding: 2rem; background: white; border-radius: var(--radius-md);">Hələ heç bir imtahan yaradılmayıb. Yuxarıdakı "+ Yeni İmtahan" düyməsindən istifadə edin.</div>`;
      return;
    }

    grid.innerHTML = exams.map(e => `
      <div class="card">
        <div class="card-top">
          <span class="card-badge badge-${e.exam_type.toLowerCase()}">${e.exam_type}</span>
          <span class="card-badge ${e.status === 'revealed_and_distributed' ? 'badge-revealed' : 'badge-pending'}">
            ${e.status_label_az}
          </span>
        </div>
        <div class="card-title">${e.title}</div>
        <div class="card-course">${e.course_code} - ${e.course_title} ${e.group_name ? `(${e.group_name})` : ''}</div>
        <div style="font-size: 0.82rem; color: var(--slate-600); margin-bottom: 0.85rem;">
          <div>Müəllim: <strong>${e.teacher_name}</strong></div>
          <div>Vərəq Sayı: <strong>${e.submission_count || 0}</strong> (Yoxlanılıb: ${e.graded_count || 0})</div>
        </div>
        <div class="card-footer">
          <button class="btn btn-sm btn-primary" onclick="app.selectExamForTutor(${e.id})">
            İmtahanı İdarə Et ➔
          </button>
        </div>
      </div>
    `).join("");
  }

  async selectExamForTutor(examId) {
    this.selectedExamId = examId;
    try {
      const res = await this.fetchWithAuth(`/api/exams/${examId}/submissions`);
      const data = await res.json();
      const exam = data.exam;
      const submissions = data.submissions;

      document.getElementById("tutorExamDetailPanel").style.display = "block";
      document.getElementById("tutorSelectedExamTitle").textContent = `${exam.course_code} - ${exam.title} (${exam.exam_type}) ${exam.group_name ? `- ${exam.group_name}` : ''}`;
      document.getElementById("tutorSelectedExamSub").textContent = `Status: ${exam.status_label_az} | Maksimal Bal: ${exam.max_score} | Yüklənmiş Vərəq: ${submissions.length}`;

      const actionsEl = document.getElementById("tutorExamActionBtns");
      let actionButtons = `
        <button class="btn btn-sm btn-primary" onclick="app.openUploadSheetModal(${exam.id})">
          📄 Vərəq Yüklə (Anonimləşdir)
        </button>
      `;

      if (exam.status === "draft") {
        actionButtons += `
          <button class="btn btn-sm btn-success" onclick="app.assignExamToTeacher(${exam.id})">
            🚀 Müəllimə Göndər
          </button>
        `;
      }

      if (exam.status === "graded") {
        actionButtons += `
          <button class="btn btn-sm btn-success" onclick="app.revealAndDistributeExam(${exam.id})">
            🔓 Anonim Nəticələri Aç və Tələbələrə Çatdır
          </button>
        `;
      }

      if (exam.status === "revealed_and_distributed") {
        actionButtons += `
          <button class="btn btn-sm btn-secondary" onclick="app.loadBiasAnalytics(${exam.id})">
            📊 Qərəzsizlik Analitikasını Göstər
          </button>
        `;
      }

      actionsEl.innerHTML = actionButtons;

      const tbody = document.getElementById("tutorSubmissionsTableBody");
      if (submissions.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; padding: 2rem; color: var(--slate-400);">Bu imtahan üçün hələ vərəq yüklənməyib. "+ Vərəq Yüklə" düyməsindən istifadə edin.</td></tr>`;
      } else {
        tbody.innerHTML = submissions.map(s => `
          <tr>
            <td><strong>${s.student_name}</strong></td>
            <td style="font-family: monospace; font-size: 0.8rem;">${s.student_email}</td>
            <td><span class="card-badge" style="background:#e0f2fe; color:#0369a1;">${s.group_name || '-'}</span></td>
            <td><span class="card-badge badge-anon">${s.anonymous_code}</span></td>
            <td>
              <a href="javascript:void(0)" onclick="app.openSheetViewer({ submissionId: ${s.id}, fileName: '${s.file_name}', anonymousCode: '${s.anonymous_code}', role: 'tutor' })" style="color: var(--accent); text-decoration: underline; font-size: 0.82rem; cursor: pointer; display: inline-flex; align-items: center; gap: 0.35rem;">
                📄 ${s.file_name}
                ${s.page_count && s.page_count > 1 ? `<span class="page-count-badge" style="font-size:0.7rem; padding:1px 6px;">${s.page_count} səh.</span>` : ''}
              </a>
            </td>
            <td>
              ${s.total_score !== null ? `<strong style="color: var(--primary); font-size: 1rem;">${s.total_score}</strong> / ${exam.max_score}` : '<span style="color: var(--slate-400);">Yoxlanılmayıb</span>'}
            </td>
            <td>
              <span style="font-size: 0.78rem; padding: 0.2rem 0.5rem; background: var(--slate-100); border-radius: var(--radius-sm);">
                ${s.activity_tag || 'Məlumat yoxdur'}
              </span>
            </td>
            <td>
              ${s.total_score !== null ? `
                <button class="btn btn-sm btn-secondary" onclick="app.viewSubmissionRubricBreakdown(${s.id}, '${s.anonymous_code}', ${JSON.stringify(s.criteria_scores).replace(/"/g, '&quot;')}, '${encodeURIComponent(s.feedback || '')}')">
                  Rubrik Şərhi
                </button>
              ` : '<span style="color: var(--slate-400); font-size: 0.8rem;">Gözləyir</span>'}
            </td>
          </tr>
        `).join("");
      }

      if (exam.status === "revealed_and_distributed") {
        this.loadBiasAnalytics(exam.id);
      } else {
        document.getElementById("biasAnalyticsBox").style.display = "none";
      }

    } catch (e) {
      this.showToast("İmtahan detallarını yükləmək mümkün olmadı.", "error");
    }
  }

  async assignExamToTeacher(examId) {
    if (!confirm("Bütün imtahan vərəqləri anonimləşdirilərək fənn müəlliminin yoxlama növbəsinə göndəriləcək. Davam edilsin?")) return;
    try {
      const res = await this.fetchWithAuth(`/api/exams/${examId}/assign-to-teacher`, { method: "POST" });
      const data = await res.json();
      if (res.ok) {
        this.showToast(data.message, "success");
        this.selectExamForTutor(examId);
        this.loadTutorDashboard();
      } else {
        this.showToast(data.detail || "Xəta baş verdi.", "error");
      }
    } catch {
      this.showToast("Serverlə əlaqə xətası.", "error");
    }
  }

  async revealAndDistributeExam(examId) {
    if (!confirm("Anonim şifrələr açılacaq və hər bir tələbənin Midterm/Final balı fərdi kabinetinə və bildirişinə çatdırılacaq. Təsdiq edirsiniz?")) return;
    try {
      const res = await this.fetchWithAuth(`/api/tutor/exams/${examId}/reveal`, { method: "POST" });
      const data = await res.json();
      if (res.ok) {
        this.showToast(data.message, "success");
        this.selectExamForTutor(examId);
        this.loadTutorDashboard();
      } else {
        this.showToast(data.detail || "Xəta baş verdi.", "error");
      }
    } catch {
      this.showToast("Nəticələri açmaq mümkün olmadı.", "error");
    }
  }

  async loadBiasAnalytics(examId) {
    try {
      const res = await this.fetchWithAuth(`/api/tutor/exams/${examId}/analytics`);
      if (!res.ok) return;
      const data = await res.json();
      const analytics = data.analytics;

      const box = document.getElementById("biasAnalyticsBox");
      box.style.display = "block";

      document.getElementById("biasInsightText").textContent = analytics.key_insight_az;

      const statsEl = document.getElementById("biasStatsCards");
      statsEl.innerHTML = `
        <div class="comparison-card">
          <div class="stat-title">Sakit / Az İştirak Edən Tələbələr</div>
          <div class="comparison-metric">
            <span>Obyektiv Anonim Rubrik Balı:</span>
            <strong>${analytics.quiet_avg_blind_score}</strong>
          </div>
          <div class="progress-bar-bg">
            <div class="progress-bar-fill fill-blind" style="width: ${analytics.quiet_avg_blind_score}%"></div>
          </div>
          <div class="comparison-metric">
            <span>Subyektiv İlkin Gözlənti:</span>
            <strong>${analytics.quiet_avg_prior_impression}</strong>
          </div>
          <div class="progress-bar-bg">
            <div class="progress-bar-fill fill-prior" style="width: ${analytics.quiet_avg_prior_impression}%"></div>
          </div>
          <div style="font-size: 0.8rem; color: #059669; font-weight: 700;">
            🚀 Obyektiv Qazanc: +${analytics.quiet_boost_points} bal
          </div>
        </div>

        <div class="comparison-card">
          <div class="stat-title">Fəal / Çox Danışan Tələbələr</div>
          <div class="comparison-metric">
            <span>Obyektiv Anonim Rubrik Balı:</span>
            <strong>${analytics.outspoken_avg_blind_score}</strong>
          </div>
          <div class="progress-bar-bg">
            <div class="progress-bar-fill fill-blind" style="width: ${analytics.outspoken_avg_blind_score}%"></div>
          </div>
          <div class="comparison-metric">
            <span>Subyektiv İlkin Gözlənti:</span>
            <strong>${analytics.outspoken_avg_prior_impression}</strong>
          </div>
          <div class="progress-bar-bg">
            <div class="progress-bar-fill fill-prior" style="width: ${analytics.outspoken_avg_prior_impression}%"></div>
          </div>
          <div style="font-size: 0.8rem; color: var(--slate-600);">
            Halo effekti aradan qaldırıldı
          </div>
        </div>
      `;

      const tbody = document.getElementById("biasComparisonTableBody");
      tbody.innerHTML = analytics.comparison_rows.map(r => `
        <tr>
          <td><span class="card-badge badge-anon">${r.anonymous_code}</span></td>
          <td><strong>${r.student_name}</strong></td>
          <td><span style="font-size: 0.8rem;">${r.activity_tag}</span></td>
          <td>${r.prior_impression_score}</td>
          <td><strong style="color: var(--primary);">${r.blind_exam_score}</strong></td>
          <td>
            <span style="font-weight: 700; color: ${r.delta > 0 ? '#10b981' : (r.delta < 0 ? '#ef4444' : 'inherit')}">
              ${r.delta > 0 ? `+${r.delta}` : r.delta}
            </span>
          </td>
          <td><span class="card-badge ${r.delta > 0 ? 'badge-revealed' : 'badge-pending'}">${r.bias_impact_az}</span></td>
        </tr>
      `).join("");

    } catch (e) {
      console.error("Analitika xətası:", e);
    }
  }

  // ---------------- GROUPS & PROVISIONING (TYUTOR) ----------------
  async loadTutorGroups() {
    try {
      const res = await this.fetchWithAuth("/api/groups");
      const groups = await res.json();
      const grid = document.getElementById("tutorGroupsListGrid");

      if (groups.length === 0) {
        grid.innerHTML = `<div style="grid-column:1/-1; padding:1.5rem; text-align:center; color:var(--slate-400);">Hələ heç bir qrup yaradılmayıb. "+ Yeni Qrup" düyməsindən istifadə edin.</div>`;
        return;
      }

      grid.innerHTML = groups.map(g => `
        <div class="card" style="cursor: pointer; ${this.selectedGroupId === g.id ? 'border: 2px solid var(--primary); background: #f8fafc;' : ''}" onclick="app.selectGroup(${g.id})">
          <div class="card-top">
            <span class="card-badge" style="background: #e0e7ff; color: #3730a3; font-weight: 700;">${g.name}</span>
            <span style="font-size: 0.75rem; color: var(--slate-400);">${g.student_count} tələbə</span>
          </div>
          <div class="card-title">${g.faculty}</div>
          <div style="font-size: 0.82rem; color: var(--slate-600); margin-top: 0.5rem;">
            <div>Fənn sayı: <strong>${g.course_count}</strong></div>
          </div>
          <div class="card-footer">
            <button class="btn btn-sm btn-primary" onclick="event.stopPropagation(); app.selectGroup(${g.id})">
              Qrupa Bax və İdarə Et ➔
            </button>
          </div>
        </div>
      `).join("");

      if (!this.selectedGroupId && groups.length > 0) {
        this.selectGroup(groups[0].id);
      }
    } catch (e) {
      this.showToast("Qrupları yükləmək mümkün olmadı.", "error");
    }
  }

  async selectGroup(groupId) {
    this.selectedGroupId = groupId;
    try {
      const [studentsRes, coursesRes, groupRes] = await Promise.all([
        this.fetchWithAuth(`/api/groups/${groupId}/students`),
        this.fetchWithAuth(`/api/courses?group_id=${groupId}`),
        this.fetchWithAuth(`/api/groups`)
      ]);

      const studentsData = await studentsRes.json();
      const courses = await coursesRes.json();
      const groups = await groupRes.json();
      const currentGroup = groups.find(g => g.id === groupId) || { name: `Qrup #${groupId}`, faculty: "" };

      document.getElementById("selectedGroupPane").style.display = "block";
      document.getElementById("selectedGroupNameTitle").textContent = `${currentGroup.name} - Tədris Planı və Tələbələri`;
      document.getElementById("selectedGroupFacultySub").textContent = `Fakültə: ${currentGroup.faculty} | Cəmi Fənn: ${courses.length} | Tələbə: ${studentsData.total_count}`;

      // Render courses
      const coursesGrid = document.getElementById("selectedGroupCoursesGrid");
      if (courses.length === 0) {
        coursesGrid.innerHTML = `<div style="grid-column:1/-1; padding:1.5rem; text-align:center; color:var(--slate-400); background:white; border-radius:var(--radius-sm);">Bu qrupa hələ fənn əlavə edilməyib. "+ Bu Qrupa Fənn Əlavə Et" düyməsindən istifadə edin.</div>`;
      } else {
        coursesGrid.innerHTML = courses.map(c => `
          <div class="card">
            <div class="card-top">
              <span class="card-badge" style="background:#e0f2fe; color:#0369a1; font-weight:700;">${c.code}</span>
              <span class="card-badge badge-revealed">${c.semester}</span>
            </div>
            <div class="card-title">${c.title}</div>
            <div style="font-size:0.8rem; color:var(--slate-600); margin: 0.5rem 0;">Müəllim: <strong>${c.teacher_name}</strong></div>
            <div class="card-footer" style="display: flex; gap: 0.35rem; flex-wrap: wrap;">
              <span style="font-size:0.75rem; color:var(--slate-400);">${c.exam_count} İmtahan</span>
              <button class="btn btn-sm btn-secondary" onclick="app.openCourseSectionsModal(${c.id}, '${c.code} - ${c.title}')">📖 Fənn Bölmələri</button>
              <button class="btn btn-sm btn-primary" onclick="app.openNewExamModalForCourse(${c.id})">+ İmtahan</button>
            </div>
          </div>
        `).join("");
      }

      // Render students table
      const tbody = document.getElementById("selectedGroupStudentsTableBody");
      const students = studentsData.students;
      if (students.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; padding:1.5rem; color:var(--slate-400);">Bu qrupa hələ tələbə əlavə edilməyib. "+ Bu Qrupa Tələbə Hesabı Aç" düyməsini basın.</td></tr>`;
      } else {
        tbody.innerHTML = students.map(s => `
          <tr>
            <td><strong>${s.full_name}</strong></td>
            <td style="font-family:monospace; font-size:0.82rem;">${s.email}</td>
            <td>
              ${s.must_change_password ? `
                <span class="card-badge badge-pending">⚠️ İlkin Şifrə (Dəyişmə Tələb Olunur)</span>
              ` : `
                <span class="card-badge badge-revealed">✅ Şəxsi Şifrə Qeydə Alınıb</span>
              `}
            </td>
            <td>
              ${s.initial_password ? `
                <code style="background:#f1f5f9; padding:0.2rem 0.4rem; border-radius:4px; font-weight:700;">${s.initial_password}</code>
              ` : `<span style="color:var(--slate-400); font-size:0.8rem;">Dəyişdirilib (Gizli)</span>`}
            </td>
            <td style="font-size:0.78rem; color:var(--slate-500);">${new Date(s.created_at).toLocaleDateString("az-AZ")}</td>
          </tr>
        `).join("");
      }

      this.loadTutorGroups();
    } catch (e) {
      this.showToast("Qrup təfərrüatları yüklənmədi.", "error");
    }
  }

  openNewGroupModal() {
    document.getElementById("newGroupModal").classList.add("active");
  }

  async handleCreateGroup(event) {
    event.preventDefault();
    const name = document.getElementById("groupNameInput").value.trim();
    const faculty = document.getElementById("groupFacultyInput").value.trim();

    try {
      const res = await this.fetchWithAuth("/api/groups", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, faculty })
      });
      const data = await res.json();
      if (res.ok) {
        this.showToast(data.message, "success");
        this.closeModal("newGroupModal");
        this.selectedGroupId = data.group_id;
        this.loadTutorGroups();
      } else {
        this.showToast(data.detail || "Qrup yaradıla bilmədi.", "error");
      }
    } catch {
      this.showToast("Xəta baş verdi.", "error");
    }
  }

  async openProvisionStudentModal() {
    const select = document.getElementById("provGroupSelect");
    select.innerHTML = "<option>Qruplar yüklənir...</option>";

    try {
      const res = await this.fetchWithAuth("/api/groups");
      const groups = await res.json();
      select.innerHTML = groups.map(g => `
        <option value="${g.id}" ${this.selectedGroupId === g.id ? 'selected' : ''}>${g.name} (${g.faculty})</option>
      `).join("");

      document.getElementById("provisionStudentModal").classList.add("active");
    } catch {
      this.showToast("Qrupları yükləmək mümkün olmadı.", "error");
    }
  }

  openProvisionStudentModalForSelectedGroup() {
    this.openProvisionStudentModal();
  }

  generateRandomInitialPassword() {
    const chars = "abcdefghjkmnpqrstuvwxyz23456789!@#$%";
    let pwd = "start";
    for (let i = 0; i < 4; i++) {
      pwd += chars.charAt(Math.floor(Math.random() * chars.length));
    }
    pwd += "!";
    document.getElementById("provInitialPassword").value = pwd;
  }

  async handleProvisionStudent(event) {
    event.preventDefault();
    const full_name = document.getElementById("provFullName").value.trim();
    const email = document.getElementById("provEmail").value.trim();
    const group_id = parseInt(document.getElementById("provGroupSelect").value, 10);
    const initial_password = document.getElementById("provInitialPassword").value.trim();

    try {
      const res = await this.fetchWithAuth("/api/tutor/provision-student", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ full_name, email, group_id, initial_password })
      });
      const data = await res.json();
      if (res.ok) {
        this.showToast(data.message, "success");
        this.closeModal("provisionStudentModal");
        if (this.selectedGroupId === group_id) {
          this.selectGroup(group_id);
        }
      } else {
        this.showToast(data.detail || "Hesab açıla bilmədi.", "error");
      }
    } catch {
      this.showToast("Xəta baş verdi.", "error");
    }
  }

  // ---------------- MÜƏLLİM WORKFLOW (ANONYMOUS GRADING) ----------------
  async loadTeacherQueue() {
    try {
      const res = await this.fetchWithAuth("/api/teacher/queue");
      if (!res.ok) return;
      const data = await res.json();
      const queue = data.queue;

      const tbody = document.getElementById("teacherQueueTableBody");
      if (queue.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; padding: 2rem; color: var(--slate-400);">Yoxlama növbənizdə heç bir vərəq yoxdur. Tyutor tərəfindən göndəriləndə burada əks olunacaq.</td></tr>`;
        return;
      }

      tbody.innerHTML = queue.map(item => `
        <tr>
          <td><span class="card-badge badge-anon">${item.anonymous_code}</span></td>
          <td>${item.course_code} - ${item.course_title}</td>
          <td><span class="card-badge badge-${item.exam_type.toLowerCase()}">${item.exam_type}</span></td>
          <td>
            <a href="javascript:void(0)" onclick="app.openSheetViewer({ submissionId: ${item.submission_id}, fileName: '${item.file_name}', anonymousCode: '${item.anonymous_code}', role: 'teacher' })" style="color: var(--accent); text-decoration: underline; font-size: 0.82rem; cursor: pointer; display: inline-flex; align-items: center; gap: 0.35rem;">
              📄 ${item.anonymous_code} (${item.file_name.endsWith('.pdf') ? 'PDF' : item.file_name.split('.').pop().toUpperCase()})
              ${item.page_count && item.page_count > 1 ? `<span class="page-count-badge" style="font-size:0.7rem; padding:1px 6px;">${item.page_count} səh.</span>` : ''}
            </a>
          </td>
          <td>
            <span class="card-badge ${item.total_score !== null ? 'badge-revealed' : 'badge-pending'}">
              ${item.total_score !== null ? 'Yoxlanılıb' : 'Yoxlama Gözləyir'}
            </span>
          </td>
          <td>
            ${item.total_score !== null ? `<strong style="color: var(--primary); font-size: 1.05rem;">${item.total_score}</strong> / ${item.max_score}` : '<span style="color: var(--slate-400);">-</span>'}
          </td>
          <td>
            <button class="btn btn-sm btn-primary" onclick="app.openGradeModal(${item.submission_id})">
              ✍️ Rubrik ilə Yoxla
            </button>
          </td>
        </tr>
      `).join("");
    } catch (e) {
      this.showToast("Müəllim növbəsini yükləmək mümkün olmadı.", "error");
    }
  }

  async openGradeModal(submissionId) {
    try {
      const res = await this.fetchWithAuth(`/api/teacher/submissions/${submissionId}`);
      if (!res.ok) {
        this.showToast("Vərəq tapılmadı.", "error");
        return;
      }
      const sub = await res.json();

      document.getElementById("gradeSubmissionId").value = sub.submission_id;
      document.getElementById("gradeModalTitle").textContent = `${sub.course_code} - ${sub.exam_title} (${sub.exam_type})`;
      document.getElementById("gradeModalAnonCode").textContent = `Anonim İmtahan Kodu: ${sub.anonymous_code} (Maksimal Bal: ${sub.max_score})`;
      document.getElementById("gradeModalFileName").textContent = sub.file_name;
      document.getElementById("gradeModalPreview").textContent = sub.content_preview || "Tələbə həlli";
      this.currentSubmissionPreviewUrl = `/uploads/${sub.file_name}`;
      this.currentSubmissionId = sub.submission_id;
      this.currentSubmissionFileName = sub.file_name;
      this.currentSubmissionAnonCode = sub.anonymous_code;

      const inlineViewer = document.getElementById("gradeModalInlineViewer");
      const btnToggle = document.getElementById("btnToggleInlineSheet");
      if (inlineViewer) {
        inlineViewer.style.display = "none";
        inlineViewer.innerHTML = "";
      }
      if (btnToggle) btnToggle.textContent = "👁️ Vərəqə Baxış";
      if (this.inlineBlobUrl) {
        URL.revokeObjectURL(this.inlineBlobUrl);
        this.inlineBlobUrl = null;
      }

      this.currentRubricCriteria = sub.rubric || [];
      const container = document.getElementById("rubricCriteriaContainer");

      const existingScoresMap = {};
      if (sub.criteria_scores && Array.isArray(sub.criteria_scores)) {
        sub.criteria_scores.forEach(cs => {
          existingScoresMap[cs.name] = cs.points;
        });
      }

      container.innerHTML = this.currentRubricCriteria.map((c, idx) => {
        const val = existingScoresMap[c.name] !== undefined ? existingScoresMap[c.name] : Math.round(c.max_points * 0.8);
        return `
          <div style="background: var(--slate-50); border: 1px solid var(--slate-200); border-radius: var(--radius-sm); padding: 0.85rem; margin-bottom: 0.75rem;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.35rem;">
              <label style="font-weight: 700; font-size: 0.85rem; color: var(--slate-800);">
                ${c.name}
              </label>
              <span style="font-size: 0.8rem; font-weight: 700; color: var(--primary);">
                Maksimum: ${c.max_points} bal
              </span>
            </div>
            <p style="font-size: 0.75rem; color: var(--slate-600); margin-bottom: 0.5rem;">${c.description || ''}</p>
            <div style="display: flex; gap: 0.75rem; align-items: center;">
              <input type="range" min="0" max="${c.max_points}" step="1" value="${val}" class="rubric-slider" data-idx="${idx}" oninput="app.updateRubricSlider(${idx}, this.value)" style="flex: 1;">
              <input type="number" min="0" max="${c.max_points}" step="1" value="${val}" class="form-input rubric-num" id="critNum_${idx}" data-idx="${idx}" oninput="app.updateRubricNumber(${idx}, this.value)" style="width: 80px; text-align: center; font-weight: 700;">
            </div>
          </div>
        `;
      }).join("");

      document.getElementById("gradeFeedback").value = sub.feedback || "";
      this.recalculateTotalScore();

      document.getElementById("gradeSheetModal").classList.add("active");
    } catch {
      this.showToast("Qiymətləndirmə pəncərəsini açmaq mümkün olmadı.", "error");
    }
  }

  updateRubricSlider(idx, val) {
    const numInput = document.getElementById(`critNum_${idx}`);
    if (numInput) numInput.value = val;
    this.recalculateTotalScore();
  }

  updateRubricNumber(idx, val) {
    const slider = document.querySelector(`.rubric-slider[data-idx="${idx}"]`);
    if (slider) slider.value = val;
    this.recalculateTotalScore();
  }

  recalculateTotalScore() {
    let total = 0;
    this.currentRubricCriteria.forEach((c, idx) => {
      const numInput = document.getElementById(`critNum_${idx}`);
      const val = numInput ? parseFloat(numInput.value) || 0 : 0;
      total += val;
    });
    document.getElementById("calculatedTotalScore").textContent = total.toFixed(1);
  }

  viewCurrentExamSheet() {
    if (!this.currentSubmissionId && !this.currentSubmissionFileName) return;
    this.openSheetViewer({
      submissionId: this.currentSubmissionId,
      fileName: this.currentSubmissionFileName,
      anonymousCode: this.currentSubmissionAnonCode,
      role: "teacher"
    });
  }

  async toggleInModalSheetPreview() {
    const container = document.getElementById("gradeModalInlineViewer");
    const btn = document.getElementById("btnToggleInlineSheet");
    if (!container || !btn) return;

    if (container.style.display !== "none") {
      container.style.display = "none";
      btn.textContent = "👁️ Vərəqə Baxış";
      if (this.inlineBlobUrl) {
        URL.revokeObjectURL(this.inlineBlobUrl);
        this.inlineBlobUrl = null;
      }
      container.innerHTML = "";
      return;
    }

    container.style.display = "block";
    btn.textContent = "🙈 Vərəqi Gizlət";
    container.innerHTML = `
      <div style="text-align: center; padding: 1.5rem; color: var(--slate-500); font-size: 0.85rem;">
        Vərəq yüklənir...
      </div>
    `;

    try {
      if (this.inlineBlobUrl) {
        URL.revokeObjectURL(this.inlineBlobUrl);
        this.inlineBlobUrl = null;
      }

      let fetchUrl = `/api/teacher/submissions/${this.currentSubmissionId}/sheet`;
      const res = await this.fetchWithAuth(fetchUrl);
      if (!res.ok) {
        let msg = `Xəta kodu: ${res.status}`;
        try {
          const errJson = await res.json();
          if (errJson.detail) msg = errJson.detail;
        } catch {}
        throw new Error(msg);
      }
      const contentType = (res.headers.get("content-type") || "").toLowerCase();
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      this.inlineBlobUrl = blobUrl;

      if (contentType.includes("pdf")) {
        container.innerHTML = `
          <iframe src="${blobUrl}#toolbar=0" style="width: 100%; height: 420px; border: 1px solid var(--slate-200); border-radius: var(--radius-sm); background: white;"></iframe>
        `;
      } else if (contentType.includes("image")) {
        container.innerHTML = `
          <div style="max-height: 420px; overflow: auto; text-align: center; background: var(--slate-100); padding: 0.5rem; border-radius: var(--radius-sm);">
            <img src="${blobUrl}" alt="İmtahan Vərəqi" style="max-width: 100%; height: auto; border-radius: var(--radius-sm);">
          </div>
        `;
      } else {
        const text = await blob.text();
        container.innerHTML = `
          <pre style="max-height: 380px; overflow-y: auto; background: var(--slate-100); padding: 0.75rem; border-radius: var(--radius-sm); font-size: 0.82rem; white-space: pre-wrap; font-family: monospace;">${this.escapeHtml(text)}</pre>
        `;
      }
    } catch (e) {
      container.innerHTML = `
        <div style="color: var(--danger); font-size: 0.82rem; padding: 0.5rem;">
          Vərəqi açmaq mümkün olmadı: ${this.escapeHtml(e.message)}
        </div>
      `;
    }
  }

  async openSheetViewer({ submissionId, fileName, anonymousCode, role = "teacher" }) {
    this.closeModal("sheetViewerModal");
    const modal = document.getElementById("sheetViewerModal");
    const titleEl = document.getElementById("sheetViewerTitle");
    const subTitleEl = document.getElementById("sheetViewerSubTitle");
    const bodyEl = document.getElementById("sheetViewerBody");
    const fileInfoEl = document.getElementById("sheetViewerFileInfo");
    const downloadBtn = document.getElementById("sheetViewerDownloadBtn");

    const displayTitle = anonymousCode ? `Anonim İmtahan Vərəqi: ${anonymousCode}` : (fileName || "İmtahan Vərəqi");
    titleEl.textContent = displayTitle;
    subTitleEl.textContent = role === "teacher"
      ? "Müəllim üçün tam anonimləşdirilmiş yoxlama baxışı"
      : "Tyutor baxışı (tələbə vərəqi)";
    fileInfoEl.textContent = `Fayl: ${fileName || anonymousCode}`;

    if (downloadBtn) {
      downloadBtn.style.display = "none";
      downloadBtn.removeAttribute("href");
    }

    bodyEl.innerHTML = `
      <div style="text-align: center; padding: 3rem; color: var(--slate-500);">
        <div style="margin: 0 auto 1rem; width: 36px; height: 36px; border: 3px solid var(--slate-200); border-top-color: var(--primary); border-radius: 50%; animation: spin 1s linear infinite;"></div>
        <p>İmtahan vərəqi təhlükəsiz şəkildə yüklənir...</p>
      </div>
    `;

    modal.classList.add("active");

    try {
      if (this.activeBlobUrl) {
        URL.revokeObjectURL(this.activeBlobUrl);
        this.activeBlobUrl = null;
      }

      let fetchUrl = "";
      if (submissionId && role === "teacher") {
        fetchUrl = `/api/teacher/submissions/${submissionId}/sheet`;
      } else if (submissionId && role === "tutor") {
        fetchUrl = `/api/tutor/submissions/${submissionId}/sheet`;
      } else if (submissionId && role === "student") {
        fetchUrl = `/api/student/submissions/${submissionId}/sheet`;
      } else if (fileName) {
        fetchUrl = `/uploads/${encodeURIComponent(fileName)}`;
      } else {
        throw new Error("Vərəq ünvanı təyin edilməyib.");
      }

      const res = await this.fetchWithAuth(fetchUrl);
      if (!res.ok) {
        let msg = `Xəta kodu: ${res.status}`;
        try {
          const errJson = await res.json();
          if (errJson.detail) msg = errJson.detail;
        } catch {}
        throw new Error(msg);
      }

      const contentType = (res.headers.get("content-type") || "").toLowerCase();
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      this.activeBlobUrl = blobUrl;

      if (downloadBtn) {
        const directUrl = `${fetchUrl}${fetchUrl.includes('?') ? '&' : '?'}token=${encodeURIComponent(this.token)}`;
        downloadBtn.href = directUrl;
        downloadBtn.target = "_blank";
        downloadBtn.removeAttribute("download");
        downloadBtn.style.display = "inline-flex";
      }

      const fnLower = (fileName || "").toLowerCase();
      if (contentType.includes("pdf")) {
        bodyEl.innerHTML = `
          <iframe src="${blobUrl}#toolbar=1" style="width: 100%; height: 75vh; border: 1px solid var(--slate-200); border-radius: var(--radius-sm); background: white;"></iframe>
        `;
      } else if (contentType.includes("image")) {
        bodyEl.innerHTML = `
          <div style="max-height: 75vh; overflow: auto; width: 100%; text-align: center; padding: 1rem; background: var(--slate-100); border-radius: var(--radius-sm);">
            <img src="${blobUrl}" alt="İmtahan Vərəqi" style="max-width: 100%; height: auto; border-radius: var(--radius-sm); box-shadow: var(--shadow-md);">
          </div>
        `;
      } else if (contentType.includes("officedocument") || contentType.includes("word") || contentType.includes("presentation") || fnLower.endsWith(".docx") || fnLower.endsWith(".doc") || fnLower.endsWith(".pptx") || fnLower.endsWith(".ppt")) {
        bodyEl.innerHTML = `
          <div style="text-align: center; padding: 3rem 1.5rem; background: var(--slate-50); border-radius: var(--radius-sm); border: 1px solid var(--slate-200); width: 100%;">
            <div style="font-size: 3.5rem; margin-bottom: 0.75rem;">📑</div>
            <h4 style="font-size: 1.15rem; font-weight: 700; margin-bottom: 0.5rem; color: var(--primary);">${this.escapeHtml(fileName || 'Fənn Sənədi')}</h4>
            <p style="color: var(--slate-600); margin-bottom: 1.5rem; font-size: 0.88rem;">Sənəd in-app təhlükəsiz oxucu üçün hazırdır. Aşağıdakı düymə ilə sənədi dərhal aça bilərsiniz.</p>
            <a href="${blobUrl}" download="${fileName || 'file'}" class="btn btn-primary" style="text-decoration: none; display: inline-flex; align-items: center; gap: 0.4rem;">
              ⬇️ Sənədi Endir və Aç
            </a>
          </div>
        `;
      } else if (contentType.includes("video") || fnLower.endsWith(".mp4") || fnLower.endsWith(".webm")) {
        bodyEl.innerHTML = `
          <div style="width: 100%; text-align: center; background: black; border-radius: var(--radius-sm); padding: 0.5rem;">
            <video src="${blobUrl}" controls autoplay style="max-width: 100%; max-height: 70vh; border-radius: var(--radius-sm);"></video>
          </div>
        `;
      } else {
        const text = await blob.text();
        bodyEl.innerHTML = `
          <div style="width: 100%; max-height: 75vh; overflow-y: auto; background: var(--slate-50); border: 1px solid var(--slate-200); border-radius: var(--radius-sm); padding: 1.25rem;">
            <pre style="margin: 0; font-family: monospace; font-size: 0.9rem; white-space: pre-wrap; word-break: break-word; color: var(--slate-800);">${this.escapeHtml(text)}</pre>
          </div>
        `;
      }
    } catch (e) {
      bodyEl.innerHTML = `
        <div style="text-align: center; padding: 3rem; color: var(--danger);">
          <p style="font-weight: 700; margin-bottom: 0.5rem;">İmtahan vərəqini yükləmək mümkün olmadı.</p>
          <p style="font-size: 0.85rem; color: var(--slate-600);">${this.escapeHtml(e.message || 'Xəta baş verdi.')}</p>
        </div>
      `;
    }
  }

  closeSheetViewer() {
    this.closeModal("sheetViewerModal");
  }

  escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  async handleSaveGrade(event) {
    event.preventDefault();
    const submissionId = document.getElementById("gradeSubmissionId").value;
    const feedback = document.getElementById("gradeFeedback").value.trim();

    const criteria_scores = this.currentRubricCriteria.map((c, idx) => {
      const numInput = document.getElementById(`critNum_${idx}`);
      const points = numInput ? parseFloat(numInput.value) || 0 : 0;
      return {
        name: c.name,
        max_points: c.max_points,
        points: points
      };
    });

    try {
      const res = await this.fetchWithAuth(`/api/teacher/submissions/${submissionId}/grade`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ criteria_scores, feedback }),
      });

      const data = await res.json();
      if (res.ok) {
        this.showToast(data.message, "success");
        this.closeModal("gradeSheetModal");
        this.loadTeacherQueue();
      } else {
        this.showToast(data.detail || "Xəta baş verdi.", "error");
      }
    } catch {
      this.showToast("Qiymət saxlanılarkən xəta baş verdi.", "error");
    }
  }

  // ---------------- TƏLƏBƏ ŞƏXSİ KABİNETİ (GROUP SUBJECTS) ----------------
  async loadStudentGrades() {
    try {
      const res = await this.fetchWithAuth("/api/student/grades");
      if (!res.ok) return;
      const data = await res.json();

      document.getElementById("studentWelcomeTitle").textContent = `Tələbə Şəxsi Kabineti: ${data.student_name}`;
      document.getElementById("studentGroupSubTitle").textContent = `Qrup: ${data.group_name} (${data.group_faculty}) | Şəxsi Giriş və İmtahan Nəticələri`;

      document.getElementById("studentCourseCount").textContent = data.summary.enrolled_courses_count;
      document.getElementById("studentGradedExamsCount").textContent = data.summary.graded_exams_count;
      document.getElementById("studentAvgGrade").textContent = data.summary.average_revealed_score;

      const container = document.getElementById("studentCoursesList");
      if (data.courses.length === 0) {
        container.innerHTML = `<div style="text-align: center; padding: 2rem; background: white; border-radius: var(--radius-md);">Hələ heç bir fənn qeydiyyatınız tapılmadı.</div>`;
        return;
      }

      container.innerHTML = data.courses.map(c => `
        <div class="student-course-card">
          <div class="student-course-header">
            <div>
              <h3 style="font-size: 1.15rem; font-weight: 700;">${c.course_code} - ${c.course_title}</h3>
              <p style="font-size: 0.78rem; opacity: 0.85;">Semestr: ${c.semester} | Müəllim: ${c.teacher_name} | Tyutor: ${c.tutor_name}</p>
            </div>
            <span class="card-badge" style="background: rgba(255,255,255,0.2); color:white; font-size:0.75rem;">
              👥 ${data.group_name} Fənni
            </span>
          </div>

          <div class="student-exams-row">
            <!-- Midterm Pane -->
            <div class="student-exam-pane">
              <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem;">
                <span class="card-badge badge-midterm" style="font-size: 0.8rem;">Midterm (Aralıq)</span>
                <span class="card-badge ${c.midterm && c.midterm.is_revealed ? 'badge-revealed' : 'badge-pending'}">
                  ${c.midterm ? c.midterm.status_label_az : 'İmtahan Planlaşdırılmayıb'}
                </span>
              </div>

              ${c.midterm ? `
                <div class="grade-display">
                  <span class="big-score">${c.midterm.is_revealed && c.midterm.total_score !== null ? c.midterm.total_score : '••'}</span>
                  <span class="max-score-sub">/ ${c.midterm.max_score} bal</span>
                </div>

                ${c.midterm.is_revealed && c.midterm.criteria_scores ? `
                  <div class="rubric-criteria-list">
                    <strong style="display: block; margin-bottom: 0.35rem; color: var(--slate-700);">Rubrik Qiymətləndirməsi:</strong>
                    ${c.midterm.criteria_scores.map(cs => `
                      <div class="rubric-item">
                        <span>${cs.name}</span>
                        <strong>${cs.points} / ${cs.max_points}</strong>
                      </div>
                    `).join("")}
                  </div>
                ` : ''}

                ${c.midterm.is_revealed && c.midterm.feedback ? `
                  <div style="margin-top: 0.85rem; padding: 0.75rem; background: #f8fafc; border-left: 3px solid var(--accent); border-radius: 0 4px 4px 0; font-size: 0.82rem;">
                    <strong>Müəllim Rəyi:</strong> ${c.midterm.feedback}
                  </div>
                ` : ''}

                ${c.midterm.is_revealed && c.midterm.has_submission ? `
                  <button class="btn btn-sm btn-secondary" onclick="app.openSheetViewer({ submissionId: ${c.midterm.submission_id}, fileName: '${c.midterm.file_name}', role: 'student' })" style="margin-top: 0.65rem; width: 100%; display: flex; align-items: center; justify-content: center; gap: 0.35rem;">
                    📄 İmtahan Vərəqimə Bax (${c.midterm.page_count || 1} səhifə)
                  </button>
                ` : ''}
              ` : `
                <div style="color: var(--slate-400); font-size: 0.85rem; padding: 1.5rem 0;">Aralıq imtahanı qeydə alınmayıb.</div>
              `}
            </div>

            <!-- Final Pane -->
            <div class="student-exam-pane">
              <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem;">
                <span class="card-badge badge-final" style="font-size: 0.8rem;">Final (Yekun)</span>
                <span class="card-badge ${c.final && c.final.is_revealed ? 'badge-revealed' : 'badge-pending'}">
                  ${c.final ? c.final.status_label_az : 'İmtahan Planlaşdırılmayıb'}
                </span>
              </div>

              ${c.final ? `
                <div class="grade-display">
                  <span class="big-score">${c.final.is_revealed && c.final.total_score !== null ? c.final.total_score : '••'}</span>
                  <span class="max-score-sub">/ ${c.final.max_score} bal</span>
                </div>

                ${c.final.is_revealed && c.final.criteria_scores ? `
                  <div class="rubric-criteria-list">
                    <strong style="display: block; margin-bottom: 0.35rem; color: var(--slate-700);">Rubrik Qiymətləndirməsi:</strong>
                    ${c.final.criteria_scores.map(cs => `
                      <div class="rubric-item">
                        <span>${cs.name}</span>
                        <strong>${cs.points} / ${cs.max_points}</strong>
                      </div>
                    `).join("")}
                  </div>
                ` : ''}

                ${c.final.is_revealed && c.final.feedback ? `
                  <div style="margin-top: 0.85rem; padding: 0.75rem; background: #f8fafc; border-left: 3px solid var(--accent); border-radius: 0 4px 4px 0; font-size: 0.82rem;">
                    <strong>Müəllim Rəyi:</strong> ${c.final.feedback}
                  </div>
                ` : ''}

                ${c.final.is_revealed && c.final.has_submission ? `
                  <button class="btn btn-sm btn-secondary" onclick="app.openSheetViewer({ submissionId: ${c.final.submission_id}, fileName: '${c.final.file_name}', role: 'student' })" style="margin-top: 0.65rem; width: 100%; display: flex; align-items: center; justify-content: center; gap: 0.35rem;">
                    📄 İmtahan Vərəqimə Bax (${c.final.page_count || 1} səhifə)
                  </button>
                ` : ''}
              ` : `
                <div style="color: var(--slate-400); font-size: 0.85rem; padding: 1.5rem 0;">Yekun imtahanı qeydə alınmayıb.</div>
              `}
            </div>
          </div>

          <!-- Blackboard Sections & Attendance Bar -->
          <div style="margin-top: 1.25rem; padding-top: 1rem; border-top: 1px solid var(--slate-200);">
            <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.75rem;">
              <div style="display: flex; align-items: center; gap: 0.5rem;">
                <span style="font-weight: 700; font-size: 0.9rem; color: var(--primary);">⏱️ Qayıb Limiti və Davamiyyət:</span>
                <span class="card-badge ${c.attendance.is_exceeded ? 'badge-final' : (c.attendance.is_warning ? 'badge-midterm' : 'badge-revealed')}">
                  ${c.attendance.status_az}
                </span>
              </div>
              <span style="font-size: 0.82rem; color: var(--slate-600);">
                Qayıb: <strong>${c.attendance.absent_hours} saat</strong> / Limit: ${c.attendance.absence_limit_hours} saat (${c.attendance.percentage}%)
              </span>
            </div>

            <div class="progress-track">
              <div class="progress-fill ${c.attendance.is_exceeded ? 'critical' : (c.attendance.is_warning ? 'warning' : 'normal')}" style="width: ${Math.min(c.attendance.percentage, 100)}%;"></div>
            </div>

            ${c.attendance.is_exceeded ? `
              <div class="attendance-alert alert-critical">
                ⚠️ <strong>Diqqət:</strong> Bu fənn üzrə qayıb limitini (${c.attendance.absence_limit_hours} saat) aşmısınız! İmtahana buraxılmama riski mövcuddur. Tyutorunuzla əlaqə saxlayın.
              </div>
            ` : (c.attendance.is_warning ? `
              <div class="attendance-alert alert-warning">
                ⚠️ <strong>Xəbərdarlıq:</strong> Qayıb limitinə yaxınlaşırsınız (${c.attendance.percentage}%). Dərslərdə mütəmadi iştirak etməyiniz vacibdir.
              </div>
            ` : '')}

            <button class="btn btn-sm btn-primary" onclick="app.openCourseSectionsModal(${c.course_id}, '${c.course_code} - ${c.course_title}')" style="margin-top: 0.85rem; width: 100%;">
              📖 Fənn Materialları və Bölmələri (Sillabus, Dərslər, Tapşırıqlar)
            </button>
          </div>
        </div>
      `).join("");

    } catch (e) {
      this.showToast("Tələbə nəticələrini yükləmək mümkün olmadı.", "error");
    }
  }

  // ---------------- MODAL MANAGEMENT ----------------
  async openUploadSheetModal(examId) {
    document.getElementById("uploadExamId").value = examId;
    const select = document.getElementById("uploadStudentSelect");
    select.innerHTML = "<option>Yüklənir...</option>";

    this.switchUploadMode("single");
    // Clear any previous multi-page builder files
    if (this.multiPageFiles) {
      this.multiPageFiles.forEach(item => { if (item.url) URL.revokeObjectURL(item.url); });
    }
    this.multiPageFiles = [];
    this.renderPageBuilderList();

    const fileInput = document.getElementById("uploadFileInput");
    if (fileInput) fileInput.value = "";
    const multiInput = document.getElementById("uploadMultiImagesInput");
    if (multiInput) multiInput.value = "";
    const notesInput = document.getElementById("uploadNotes");
    if (notesInput) notesInput.value = "";

    try {
      const res = await this.fetchWithAuth("/api/students-list");
      const students = await res.json();
      select.innerHTML = students.map(s => `
        <option value="${s.id}">${s.full_name} (${s.email})</option>
      `).join("");

      document.getElementById("uploadSheetModal").classList.add("active");
    } catch {
      this.showToast("Tələbə siyahısını almaq mümkün olmadı.", "error");
    }
  }

  switchUploadMode(mode) {
    this.uploadMode = mode;
    const btnSingle = document.getElementById("btnModeSingle");
    const btnMulti = document.getElementById("btnModeMulti");
    const singleSec = document.getElementById("singleFileUploadSection");
    const multiSec = document.getElementById("multiPageUploadSection");

    if (mode === "multi") {
      btnSingle.classList.remove("active");
      btnMulti.classList.add("active");
      singleSec.style.display = "none";
      multiSec.style.display = "block";
    } else {
      btnSingle.classList.add("active");
      btnMulti.classList.remove("active");
      singleSec.style.display = "block";
      multiSec.style.display = "none";
    }
  }

  handleMultiImagesSelected(event) {
    const files = Array.from(event.target.files || []);
    if (files.length === 0) return;

    for (const f of files) {
      const url = URL.createObjectURL(f);
      this.multiPageFiles.push({
        id: Math.random().toString(36).substring(2, 9),
        file: f,
        name: f.name,
        size: (f.size / 1024).toFixed(1) + " KB",
        url: url
      });
    }

    this.renderPageBuilderList();
  }

  renderPageBuilderList() {
    const container = document.getElementById("pageBuilderListContainer");
    const badge = document.getElementById("multiPageCountBadge");
    if (!container) return;

    const count = this.multiPageFiles ? this.multiPageFiles.length : 0;
    if (badge) {
      badge.textContent = `${count} səhifə seçilib${count > 6 ? ' (əlavə vərəqlərlə)' : ''}`;
    }

    if (count === 0) {
      container.innerHTML = `
        <div style="text-align: center; padding: 1.5rem; color: var(--slate-400); font-size: 0.82rem;">
          Hələ heç bir səhifə şəkli seçilməyib. Yuxarıdan çoxsaylı şəkil seçin.
        </div>
      `;
      return;
    }

    container.innerHTML = this.multiPageFiles.map((item, idx) => `
      <div class="page-builder-item">
        <div style="display: flex; align-items: center; gap: 0.75rem;">
          <img src="${item.url}" class="page-thumb-preview" alt="Səhifə ${idx + 1}">
          <div>
            <div style="font-weight: 700; font-size: 0.85rem; color: var(--primary);">
              Səhifə ${idx + 1} ${idx >= 6 ? '<span style="font-size:0.7rem; color:var(--accent); font-weight:normal;">(Əlavə vərəq)</span>' : ''}
            </div>
            <div style="font-size: 0.74rem; color: var(--slate-500); word-break: break-all;">
              ${this.escapeHtml(item.name)} (${item.size})
            </div>
          </div>
        </div>
        <div class="page-order-btns">
          <button type="button" class="btn-order" onclick="app.movePage(${idx}, -1)" ${idx === 0 ? 'disabled' : ''} title="Yuxarı qaldır">⬆️</button>
          <button type="button" class="btn-order" onclick="app.movePage(${idx}, 1)" ${idx === count - 1 ? 'disabled' : ''} title="Aşağı endir">⬇️</button>
          <button type="button" class="btn-order" onclick="app.removePage(${idx})" title="Sil" style="color: var(--danger);">❌</button>
        </div>
      </div>
    `).join("");
  }

  movePage(index, direction) {
    const targetIdx = index + direction;
    if (targetIdx < 0 || targetIdx >= this.multiPageFiles.length) return;
    const temp = this.multiPageFiles[index];
    this.multiPageFiles[index] = this.multiPageFiles[targetIdx];
    this.multiPageFiles[targetIdx] = temp;
    this.renderPageBuilderList();
  }

  removePage(index) {
    const removed = this.multiPageFiles.splice(index, 1);
    if (removed[0] && removed[0].url) {
      URL.revokeObjectURL(removed[0].url);
    }
    this.renderPageBuilderList();
  }

  async handleUploadSubmission(event) {
    event.preventDefault();
    const examId = document.getElementById("uploadExamId").value;
    const studentId = document.getElementById("uploadStudentSelect").value;
    const notes = document.getElementById("uploadNotes").value;

    const formData = new FormData();
    formData.append("student_id", studentId);
    formData.append("preview_notes", notes);

    if (this.uploadMode === "multi") {
      if (this.multiPageFiles.length === 0) {
        this.showToast("Zəhmət olmasa ən azı 1 səhifə şəkli seçin.", "warning");
        return;
      }
      for (const item of this.multiPageFiles) {
        formData.append("files", item.file);
      }
      formData.append("page_count", this.multiPageFiles.length);
    } else {
      const fileInput = document.getElementById("uploadFileInput");
      if (fileInput.files.length > 0) {
        formData.append("file", fileInput.files[0]);
      }
    }

    const submitBtn = document.getElementById("btnSubmitUploadSheet");
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Birləşdirilir və Yüklənir...";
    }

    try {
      const res = await fetch(`/api/exams/${examId}/upload-submission`, {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${this.token}`
        },
        body: formData
      });

      const data = await res.json();
      if (res.ok) {
        this.showToast(data.message, "success");
        this.closeModal("uploadSheetModal");
        if (this.multiPageFiles) {
          this.multiPageFiles.forEach(item => { if (item.url) URL.revokeObjectURL(item.url); });
          this.multiPageFiles = [];
        }
        this.selectExamForTutor(examId);
      } else {
        this.showToast(data.detail || "Xəta baş verdi.", "error");
      }
    } catch {
      this.showToast("Fayl yüklənərkən xəta baş verdi.", "error");
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = "Yüklə və Anonimləşdir";
      }
    }
  }

  // ---------------- BLACKBOARD SUBJECT SECTIONS & ATTENDANCE ----------------
  async openCourseSectionsModal(courseId, courseTitle, defaultTab = "syllabus") {
    const modal = document.getElementById("courseSectionsModal");
    const titleEl = document.getElementById("courseSectionsModalTitle");
    const subEl = document.getElementById("courseSectionsModalSub");
    const btnAdd = document.getElementById("btnAddMaterialBtn");

    titleEl.textContent = courseTitle || "Fənn Bölmələri";
    subEl.textContent = "Sillabus, Dərslər, Tapşırıqlar və Qayıb Limiti";

    // Show add material button only for tutor or teacher
    if (this.currentUser && (this.currentUser.role === "tutor" || this.currentUser.role === "teacher")) {
      btnAdd.style.display = "inline-flex";
    } else {
      btnAdd.style.display = "none";
    }

    modal.classList.add("active");
    this.currentCourseSectionsId = courseId;
    this.currentCourseSectionsTitle = courseTitle;

    try {
      const res = await this.fetchWithAuth(`/api/courses/${courseId}/sections`);
      if (!res.ok) {
        this.showToast("Fənn məlumatlarını yükləmək mümkün olmadı.", "error");
        return;
      }
      this.currentCourseSectionsData = await res.json();
      this.switchBlackboardTab(defaultTab);
    } catch {
      this.showToast("Xəta baş verdi.", "error");
    }
  }

  switchBlackboardTab(tabName) {
    this.activeBlackboardTab = tabName;
    const tabs = ["syllabus", "lessons", "assignments", "attendance"];
    tabs.forEach(t => {
      const tabBtn = document.getElementById(`bbTab${t.charAt(0).toUpperCase() + t.slice(1)}`);
      const panel = document.getElementById(`bbSection${t.charAt(0).toUpperCase() + t.slice(1)}`);
      if (tabBtn) {
        if (t === tabName) tabBtn.classList.add("active");
        else tabBtn.classList.remove("active");
      }
      if (panel) {
        panel.style.display = (t === tabName) ? "block" : "none";
      }
    });

    this.renderBlackboardSections();
  }

  renderBlackboardSections() {
    if (!this.currentCourseSectionsData) return;
    const data = this.currentCourseSectionsData;

    const renderMaterialItem = (m) => {
      let icon = "📄";
      let typeClass = "type-pdf";
      let typeLabel = "PDF";

      if (m.material_type === "image") { icon = "🖼️"; typeClass = "type-image"; typeLabel = "Şəkil"; }
      else if (m.material_type === "word") { icon = "📝"; typeClass = "type-word"; typeLabel = "Word"; }
      else if (m.material_type === "powerpoint") { icon = "📊"; typeClass = "type-powerpoint"; typeLabel = "PPT"; }
      else if (m.material_type === "video") { icon = "🎬"; typeClass = "type-video"; typeLabel = "Video"; }
      else if (m.material_type === "link") { icon = "🔗"; typeClass = "type-link"; typeLabel = "Keçid"; }

      const isLink = Boolean(m.link_url);
      const isTeacherOrTutor = this.currentUser && (this.currentUser.role === "tutor" || this.currentUser.role === "teacher");

      return `
        <div class="material-card">
          <div style="display: flex; align-items: flex-start; gap: 0.85rem;">
            <div style="font-size: 1.75rem;">${icon}</div>
            <div>
              <div style="display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap;">
                <strong style="font-size: 0.95rem; color: var(--primary);">${this.escapeHtml(m.title)}</strong>
                <span class="material-type-pill ${typeClass}">${typeLabel}</span>
              </div>
              ${m.description ? `<p style="font-size: 0.82rem; color: var(--slate-600); margin: 0.25rem 0 0.4rem;">${this.escapeHtml(m.description)}</p>` : ''}
              <div style="font-size: 0.74rem; color: var(--slate-400);">Tarix: ${m.created_at ? m.created_at.split(' ')[0] : '2026'}</div>
            </div>
          </div>
          <div style="display: flex; gap: 0.4rem; align-items: center;">
            ${isLink ? `
              <a href="${m.link_url}" target="_blank" class="btn btn-sm btn-secondary" style="text-decoration: none;">
                🌐 Keçidə Bax
              </a>
            ` : (m.file_name ? `
              <button class="btn btn-sm btn-primary" onclick="app.openSheetViewer({ fileName: '${m.file_name}', anonymousCode: null, role: 'student' })">
                👁️ In-App Baxış
              </button>
            ` : '')}
            ${isTeacherOrTutor ? `
              <button class="btn btn-sm btn-secondary" onclick="app.deleteMaterial(${m.id})" title="Sil" style="color: var(--danger);">
                🗑️
              </button>
            ` : ''}
          </div>
        </div>
      `;
    };

    // 1. Syllabus
    const sylList = document.getElementById("bbSyllabusList");
    if (sylList) {
      if (!data.syllabus || data.syllabus.length === 0) {
        sylList.innerHTML = `<div style="text-align: center; padding: 2rem; color: var(--slate-400);">Bu fənn üçün hələ sillabus yerləşdirilməyib.</div>`;
      } else {
        sylList.innerHTML = data.syllabus.map(renderMaterialItem).join("");
      }
    }

    // 2. Lessons
    const lesList = document.getElementById("bbLessonsList");
    if (lesList) {
      if (!data.lessons || data.lessons.length === 0) {
        lesList.innerHTML = `<div style="text-align: center; padding: 2rem; color: var(--slate-400);">Bu fənn üçün hələ dərs materialı yerləşdirilməyib.</div>`;
      } else {
        lesList.innerHTML = data.lessons.map(renderMaterialItem).join("");
      }
    }

    // 3. Assignments
    const assList = document.getElementById("bbAssignmentsList");
    if (assList) {
      if (!data.assignments || data.assignments.length === 0) {
        assList.innerHTML = `<div style="text-align: center; padding: 2rem; color: var(--slate-400);">Bu fənn üçün hələ tapşırıq və laboratoriya işi əlavə edilməyib.</div>`;
      } else {
        assList.innerHTML = data.assignments.map(renderMaterialItem).join("");
      }
    }

    // 4. Attendance
    const attContainer = document.getElementById("bbAttendanceContainer");
    if (attContainer) {
      const records = data.attendance || [];
      const isTeacherOrTutor = this.currentUser && (this.currentUser.role === "tutor" || this.currentUser.role === "teacher");

      if (this.currentUser && this.currentUser.role === "student") {
        const myAtt = records[0] || {
          total_hours: 60,
          absence_limit_hours: 15,
          absent_hours: 0,
          percentage: 0.0,
          status_az: "Normal Davamiyyət",
          is_warning: false,
          is_exceeded: false,
          notes: "Qayıb yoxdur"
        };

        attContainer.innerHTML = `
          <div class="attendance-box">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.75rem;">
              <div>
                <h4 style="font-size: 1.05rem; font-weight: 700;">Şəxsi Davamiyyət Vəziyyətiniz</h4>
                <p style="font-size: 0.8rem; color: var(--slate-600);">${this.escapeHtml(data.course.title)} (${data.course.code})</p>
              </div>
              <span class="card-badge ${myAtt.is_exceeded ? 'badge-final' : (myAtt.is_warning ? 'badge-midterm' : 'badge-revealed')}">
                ${myAtt.status_az}
              </span>
            </div>

            <div class="progress-track">
              <div class="progress-fill ${myAtt.is_exceeded ? 'critical' : (myAtt.is_warning ? 'warning' : 'normal')}" style="width: ${Math.min(myAtt.percentage, 100)}%;"></div>
            </div>

            <div style="display: flex; justify-content: space-between; font-size: 0.85rem; color: var(--slate-700); margin-top: 0.4rem;">
              <span>Cari Qayıb: <strong>${myAtt.absent_hours} saat</strong></span>
              <span>Qayıb Limiti: <strong>${myAtt.absence_limit_hours} saat</strong></span>
              <span>Ümumi Saat: <strong>${myAtt.total_hours} saat</strong></span>
              <span>İstifadə: <strong>${myAtt.percentage}%</strong></span>
            </div>

            ${myAtt.is_exceeded ? `
              <div class="attendance-alert alert-critical">
                ⚠️ <strong>Diqqət:</strong> Siz bu fənn üzrə qayıb limitini aşmısınız! Universitet qaydalarına görə imtahana buraxılmama təhlükəsi mövcuddur. Tyutorla əlaqə saxlayın.
              </div>
            ` : (myAtt.is_warning ? `
              <div class="attendance-alert alert-warning">
                ⚠️ <strong>Xəbərdarlıq:</strong> Qayıb limitinə yaxınlaşırsınız (${myAtt.percentage}%). Qalan dərslərdə mütləq iştirak etməyiniz tələb olunur.
              </div>
            ` : `
              <div style="background: #f0fdf4; border: 1px solid #bbf7d0; color: #166534; padding: 0.75rem 1rem; border-radius: var(--radius-sm); font-size: 0.84rem; margin-top: 0.75rem;">
                ✅ Davamiyyətiniz normal hədd daxilindədir.
              </div>
            `)}
          </div>
        `;
      } else {
        // Teacher / Tutor view of all students attendance
        attContainer.innerHTML = `
          <div style="background: white; border-radius: var(--radius-md); border: 1px solid var(--slate-200); padding: 1rem;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
              <div>
                <h4 style="font-size: 1rem; font-weight: 700;">Tələbələrin Davamiyyət Jurnalı</h4>
                <p style="font-size: 0.78rem; color: var(--slate-600);">Qrup tələbələri üzrə qayıb saatlarının qeydiyyatı və limit nəzarəti</p>
              </div>
            </div>

            <div class="table-responsive">
              <table class="portal-table">
                <thead>
                  <tr>
                    <th>Tələbə</th>
                    <th>E-poçt</th>
                    <th>Qrup</th>
                    <th>Qayıb Saatı</th>
                    <th>Limit</th>
                    <th>Status</th>
                    <th>Əməliyyat</th>
                  </tr>
                </thead>
                <tbody>
                  ${records.length === 0 ? `<tr><td colspan="7" style="text-align:center; padding:1.5rem; color:var(--slate-400);">Bu fənn üzrə hələ qeydiyyat yoxdur.</td></tr>` : records.map(r => `
                    <tr>
                      <td><strong>${r.student_name}</strong></td>
                      <td style="font-family: monospace; font-size:0.8rem;">${r.student_email}</td>
                      <td>${r.group_name || '-'}</td>
                      <td>
                        <strong style="color: ${r.is_exceeded ? 'var(--danger)' : (r.is_warning ? 'var(--warning)' : 'inherit')}; font-size:1rem;">
                          ${r.absent_hours} saat
                        </strong>
                      </td>
                      <td>${r.absence_limit_hours} saat (${r.percentage}%)</td>
                      <td>
                        <span class="card-badge ${r.is_exceeded ? 'badge-final' : (r.is_warning ? 'badge-midterm' : 'badge-revealed')}">
                          ${r.status_az}
                        </span>
                      </td>
                      <td>
                        <button class="btn btn-sm btn-secondary" onclick="app.openUpdateAttendanceModal(${r.student_id}, '${r.student_name}', ${r.absent_hours}, ${r.total_hours}, ${r.absence_limit_hours}, '${encodeURIComponent(r.notes || '')}')">
                          ✏️ Qayıb Qeyd Et
                        </button>
                      </td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
          </div>
        `;
      }
    }
  }

  openAddMaterialModal() {
    if (!this.currentCourseSectionsId) return;
    document.getElementById("matCourseId").value = this.currentCourseSectionsId;
    document.getElementById("matSectionSelect").value = this.activeBlackboardTab === "attendance" ? "syllabus" : this.activeBlackboardTab;
    document.getElementById("matTitle").value = "";
    document.getElementById("matDescription").value = "";
    document.getElementById("matTypeSelect").value = "pdf";
    document.getElementById("matFileInput").value = "";
    document.getElementById("matLinkUrl").value = "";
    this.handleMaterialTypeChange();

    document.getElementById("addMaterialModal").classList.add("active");
  }

  handleMaterialTypeChange() {
    const type = document.getElementById("matTypeSelect").value;
    const fileGroup = document.getElementById("matFileInputGroup");
    const linkGroup = document.getElementById("matLinkInputGroup");

    if (type === "link" || type === "video") {
      fileGroup.style.display = "block";
      linkGroup.style.display = "block";
    } else {
      fileGroup.style.display = "block";
      linkGroup.style.display = "none";
    }
  }

  async handleSaveMaterial(event) {
    event.preventDefault();
    const courseId = document.getElementById("matCourseId").value;
    const section = document.getElementById("matSectionSelect").value;
    const title = document.getElementById("matTitle").value.trim();
    const description = document.getElementById("matDescription").value.trim();
    const material_type = document.getElementById("matTypeSelect").value;
    const link_url = document.getElementById("matLinkUrl").value.trim();
    const fileInput = document.getElementById("matFileInput");

    const formData = new FormData();
    formData.append("section", section);
    formData.append("title", title);
    formData.append("description", description);
    formData.append("material_type", material_type);
    if (link_url) formData.append("link_url", link_url);
    if (fileInput.files.length > 0) formData.append("file", fileInput.files[0]);

    try {
      const res = await fetch(`/api/courses/${courseId}/materials`, {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${this.token}`
        },
        body: formData
      });

      const data = await res.json();
      if (res.ok) {
        this.showToast(data.message, "success");
        this.closeModal("addMaterialModal");
        this.openCourseSectionsModal(courseId, this.currentCourseSectionsTitle, section);
      } else {
        this.showToast(data.detail || "Xəta baş verdi.", "error");
      }
    } catch {
      this.showToast("Material əlavə edilərkən xəta baş verdi.", "error");
    }
  }

  async deleteMaterial(materialId) {
    if (!confirm("Bu materialı silmək istədiyinizə əminsiniz?")) return;
    try {
      const res = await this.fetchWithAuth(`/api/materials/${materialId}`, { method: "DELETE" });
      if (res.ok) {
        this.showToast("Material uğurla silindi.", "success");
        if (this.currentCourseSectionsId) {
          this.openCourseSectionsModal(this.currentCourseSectionsId, this.currentCourseSectionsTitle, this.activeBlackboardTab);
        }
      }
    } catch {
      this.showToast("Material silinərkən xəta baş verdi.", "error");
    }
  }

  openUpdateAttendanceModal(studentId, studentName, absentHours, totalHours, limitHours, notesEncoded) {
    document.getElementById("attCourseId").value = this.currentCourseSectionsId;
    document.getElementById("attStudentId").value = studentId;
    document.getElementById("attModalStudentName").textContent = `Tələbə: ${studentName}`;
    document.getElementById("attAbsentHours").value = absentHours;
    document.getElementById("attTotalHours").value = totalHours || 60;
    document.getElementById("attLimitHours").value = limitHours || 15;
    document.getElementById("attNotes").value = decodeURIComponent(notesEncoded || "");

    this.previewAttendanceStatus();
    document.getElementById("updateAttendanceModal").classList.add("active");
  }

  previewAttendanceStatus() {
    const absent = parseInt(document.getElementById("attAbsentHours").value, 10) || 0;
    const limit = parseInt(document.getElementById("attLimitHours").value, 10) || 15;
    const box = document.getElementById("attStatusPreviewBox");
    if (!box) return;

    const pct = ((absent / limit) * 100).toFixed(1);
    if (absent >= limit) {
      box.style.background = "var(--danger-bg)";
      box.style.border = "1px solid #fca5a5";
      box.style.color = "#991b1b";
      box.innerHTML = `⚠️ <strong>Kritik Hədd:</strong> Qayıb limiti aşılıb (${absent}/${limit} saat - ${pct}%). Sistem avtomatik olaraq tələbəyə rəsmi bildiriş göndərəcək!`;
    } else if (absent >= 0.75 * limit) {
      box.style.background = "var(--warning-bg)";
      box.style.border = "1px solid #fde68a";
      box.style.color = "#92400e";
      box.innerHTML = `⚠️ <strong>Xəbərdarlıq Həddi:</strong> Qayıb limitinə yaxınlaşır (${absent}/${limit} saat - ${pct}%). Sistem xəbərdarlıq bildirişi göndərəcək.`;
    } else {
      box.style.background = "#f0fdf4";
      box.style.border = "1px solid #bbf7d0";
      box.style.color = "#166534";
      box.innerHTML = `✅ <strong>Normal Davamiyyət:</strong> Limit daxilindədir (${absent}/${limit} saat - ${pct}%).`;
    }
  }

  async handleSaveAttendance(event) {
    event.preventDefault();
    const courseId = document.getElementById("attCourseId").value;
    const studentId = parseInt(document.getElementById("attStudentId").value, 10);
    const absentHours = parseInt(document.getElementById("attAbsentHours").value, 10);
    const totalHours = parseInt(document.getElementById("attTotalHours").value, 10);
    const limitHours = parseInt(document.getElementById("attLimitHours").value, 10);
    const notes = document.getElementById("attNotes").value.trim();

    try {
      const res = await this.fetchWithAuth(`/api/courses/${courseId}/attendance`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          student_id: studentId,
          absent_hours: absentHours,
          total_hours: totalHours,
          absence_limit_hours: limitHours,
          notes: notes
        })
      });

      const data = await res.json();
      if (res.ok) {
        this.showToast(data.message, "success");
        this.closeModal("updateAttendanceModal");
        this.openCourseSectionsModal(courseId, this.currentCourseSectionsTitle, "attendance");
      } else {
        this.showToast(data.detail || "Xəta baş verdi.", "error");
      }
    } catch {
      this.showToast("Davamiyyət yenilənərkən xəta baş verdi.", "error");
    }
  }

  async openNewCourseModal() {
    const groupSelect = document.getElementById("courseGroupSelect");
    const teacherSelect = document.getElementById("courseTeacherSelect");
    groupSelect.innerHTML = "<option>Qruplar yüklənir...</option>";
    teacherSelect.innerHTML = "<option>Müəllimlər yüklənir...</option>";

    try {
      const [groupsRes, teachersRes] = await Promise.all([
        this.fetchWithAuth("/api/groups"),
        this.fetchWithAuth("/api/teachers-list")
      ]);
      const groups = await groupsRes.json();
      const teachers = await teachersRes.json();

      groupSelect.innerHTML = groups.map(g => `
        <option value="${g.id}" ${this.selectedGroupId === g.id ? 'selected' : ''}>${g.name} (${g.faculty})</option>
      `).join("");

      teacherSelect.innerHTML = teachers.map(t => `
        <option value="${t.id}">${t.full_name} (${t.email})</option>
      `).join("");

      document.getElementById("newCourseModal").classList.add("active");
    } catch {
      this.showToast("Məlumatları yükləmək mümkün olmadı.", "error");
    }
  }

  openNewCourseModalForSelectedGroup() {
    this.openNewCourseModal();
  }

  async handleCreateCourse(event) {
    event.preventDefault();
    const code = document.getElementById("courseCode").value.trim();
    const title = document.getElementById("courseTitle").value.trim();
    const semester = document.getElementById("courseSemester").value.trim();
    const teacher_id = parseInt(document.getElementById("courseTeacherSelect").value, 10);
    const group_id = parseInt(document.getElementById("courseGroupSelect").value, 10);

    try {
      const res = await this.fetchWithAuth("/api/courses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, title, semester, teacher_id, group_id })
      });
      if (res.ok) {
        this.showToast("Yeni fənn uğurla əlavə edildi.", "success");
        this.closeModal("newCourseModal");
        this.loadTutorDashboard();
        if (this.selectedGroupId === group_id) {
          this.selectGroup(group_id);
        }
      } else {
        const d = await res.json();
        this.showToast(d.detail || "Fənn yaradıla bilmədi.", "error");
      }
    } catch {
      this.showToast("Serverlə əlaqə qurulmadı.", "error");
    }
  }

  async openNewExamModal() {
    const select = document.getElementById("examCourseSelect");
    select.innerHTML = "<option>Fənlər yüklənir...</option>";

    try {
      const res = await this.fetchWithAuth("/api/courses");
      const courses = await res.json();
      select.innerHTML = courses.map(c => `
        <option value="${c.id}">${c.code} - ${c.title} ${c.group_name ? `(${c.group_name})` : ''}</option>
      `).join("");
      document.getElementById("newExamModal").classList.add("active");
    } catch {
      this.showToast("Fənlər siyahısını yükləmək mümkün olmadı.", "error");
    }
  }

  openNewExamModalForCourse(courseId) {
    this.openNewExamModal().then(() => {
      const select = document.getElementById("examCourseSelect");
      if (select) select.value = courseId;
    });
  }

  async handleCreateExam(event) {
    event.preventDefault();
    const course_id = parseInt(document.getElementById("examCourseSelect").value, 10);
    const title = document.getElementById("examTitle").value.trim();
    const exam_type = document.getElementById("examTypeSelect").value;

    const rubricRows = document.querySelectorAll("#newExamRubricList .rubric-row");
    const rubric = [];
    let totalMax = 0;
    rubricRows.forEach(row => {
      const name = row.querySelector(".crit-name").value.trim();
      const points = parseFloat(row.querySelector(".crit-points").value) || 0;
      if (name && points > 0) {
        rubric.push({ name, max_points: points });
        totalMax += points;
      }
    });

    try {
      const res = await this.fetchWithAuth("/api/exams", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ course_id, title, exam_type, max_score: totalMax, rubric })
      });

      if (res.ok) {
        this.showToast("İmtahan və qiymətləndirmə rubriki uğurla yaradıldı.", "success");
        this.closeModal("newExamModal");
        this.loadTutorDashboard();
      } else {
        const d = await res.json();
        this.showToast(d.detail || "İmtahan yaradıla bilmədi.", "error");
      }
    } catch {
      this.showToast("Serverlə əlaqə xətası.", "error");
    }
  }

  closeModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.remove("active");
    if (modalId === "gradeSheetModal" && this.inlineBlobUrl) {
      URL.revokeObjectURL(this.inlineBlobUrl);
      this.inlineBlobUrl = null;
      const inlineViewer = document.getElementById("gradeModalInlineViewer");
      if (inlineViewer) {
        inlineViewer.style.display = "none";
        inlineViewer.innerHTML = "";
      }
      const btnToggle = document.getElementById("btnToggleInlineSheet");
      if (btnToggle) btnToggle.textContent = "👁️ Vərəqə Baxış";
    }
    if (modalId === "sheetViewerModal" && this.activeBlobUrl) {
      URL.revokeObjectURL(this.activeBlobUrl);
      this.activeBlobUrl = null;
      const bodyEl = document.getElementById("sheetViewerBody");
      if (bodyEl) bodyEl.innerHTML = "";
    }
  }

  // ---------------- TOAST NOTIFICATION HELPER ----------------
  showToast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    const icon = type === "success" ? "✅" : (type === "error" ? "❌" : "ℹ️");
    toast.innerHTML = `<span>${icon}</span> <span>${message}</span>`;
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.animation = "slideIn 0.3s reverse ease";
      setTimeout(() => toast.remove(), 280);
    }, 4000);
  }
}

// Global instance
const app = new BlindGradeApp();
