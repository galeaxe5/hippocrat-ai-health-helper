const UI_STORAGE_KEYS = {
  expandedFolders: "aihh.expandedFolders.v2",
  assistantPickerExpandedFolders: "aihh.assistantPickerExpandedFolders.v2",
};

const state = {
  documents: [],
  selectedId: null,
  activeThreadId: null,
  activeObservationId: null,
  expandedFolders: readStoredSet(UI_STORAGE_KEYS.expandedFolders),
  snapshot: null,
  assistantScope: "all",
  assistantSelectedIds: new Set(),
  assistantStorageSelectionMode: false,
  assistantPickerExpandedFolders: readStoredSet(UI_STORAGE_KEYS.assistantPickerExpandedFolders),
  reviewQueueOpen: false,
  treatmentPlan: {
    medications: [],
    note: "",
  },
  treatmentNotifiedKeys: new Set(),
  treatmentReminderTimer: null,
};

const FOLDERS = [
  { key: "lab_tests", label: "Анализы" },
  { key: "ultrasound", label: "УЗИ" },
  { key: "mri", label: "МРТ" },
  { key: "ophthalmology", label: "Офтальмолог" },
  { key: "doctor_conclusions", label: "Заключения врачей" },
  { key: "discharge_summaries", label: "Выписки" },
  { key: "prescriptions", label: "Назначения" },
  { key: "patient_guidance", label: "Памятки и методички" },
  { key: "other", label: "Другое" },
];

const DOCUMENT_TYPE_TO_FOLDER = {
  lab_result: FOLDERS[0],
  ultrasound_report: FOLDERS[1],
  mri_report: FOLDERS[2],
  imaging_study: FOLDERS[2],
  ophthalmology_report: FOLDERS[3],
  doctor_conclusion: FOLDERS[4],
  discharge_summary: FOLDERS[5],
  prescription: FOLDERS[6],
  patient_guidance: FOLDERS[7],
  unknown: FOLDERS[8],
};

const DOCUMENT_TYPE_OPTIONS = [
  { value: "lab_result", label: "Лабораторный анализ" },
  { value: "ultrasound_report", label: "Заключение УЗИ" },
  { value: "mri_report", label: "Заключение МРТ" },
  { value: "imaging_study", label: "Пакет медицинских изображений" },
  { value: "ophthalmology_report", label: "Заключение офтальмолога" },
  { value: "doctor_conclusion", label: "Заключение врача" },
  { value: "discharge_summary", label: "Выписка" },
  { value: "prescription", label: "Назначения / рецепт" },
  { value: "patient_guidance", label: "Памятка / методичка" },
  { value: "unknown", label: "Другое / не уверен" },
];

const elements = {
  uploadForm: document.querySelector("#uploadForm"),
  fileInput: document.querySelector("#fileInput"),
  uploadStatus: document.querySelector("#uploadStatus"),
  refreshButton: document.querySelector("#refreshButton"),
  reviewNextButton: document.querySelector("#reviewNextButton"),
  reviewQueuePanel: document.querySelector("#reviewQueuePanel"),
  todaySummary: document.querySelector("#todaySummary"),
  nextStepsList: document.querySelector("#nextStepsList"),
  documentsCount: document.querySelector("#documentsCount"),
  observationsCount: document.querySelector("#observationsCount"),
  attentionCount: document.querySelector("#attentionCount"),
  reviewCount: document.querySelector("#reviewCount"),
  sideColumn: document.querySelector(".side-column"),
  documentsList: document.querySelector("#documentsList"),
  storageSelectionHint: document.querySelector("#storageSelectionHint"),
  emptyDetail: document.querySelector("#emptyDetail"),
  documentDetail: document.querySelector("#documentDetail"),
  detailTitle: document.querySelector("#detailTitle"),
  detailSubtitle: document.querySelector("#detailSubtitle"),
  sourceFileLink: document.querySelector("#sourceFileLink"),
  documentType: document.querySelector("#documentType"),
  editDocumentTypeButton: document.querySelector("#editDocumentTypeButton"),
  documentTypeEditor: document.querySelector("#documentTypeEditor"),
  documentFolder: document.querySelector("#documentFolder"),
  documentDate: document.querySelector("#documentDate"),
  editDocumentDateButton: document.querySelector("#editDocumentDateButton"),
  documentDateEditor: document.querySelector("#documentDateEditor"),
  classificationConfidence: document.querySelector("#classificationConfidence"),
  reviewStatus: document.querySelector("#reviewStatus"),
  processingStatus: document.querySelector("#processingStatus"),
  reviewButton: document.querySelector("#reviewButton"),
  assistantContextLabel: document.querySelector("#assistantContextLabel"),
  assistantAllDataBlock: document.querySelector("#assistantAllDataBlock"),
  assistantSelectedDocument: document.querySelector("#assistantSelectedDocument"),
  assistantFocusButton: document.querySelector("#assistantFocusButton"),
  globalAssistantForm: document.querySelector("#globalAssistantForm"),
  globalAssistantInput: document.querySelector("#globalAssistantInput"),
  globalVoiceButton: document.querySelector("#globalVoiceButton"),
  generalIncludeDocuments: document.querySelector("#generalIncludeDocuments"),
  assistantReportButton: document.querySelector("#assistantReportButton"),
  assistantReportBox: document.querySelector("#assistantReportBox"),
  assistantReportContent: document.querySelector("#assistantReportContent"),
  assistantChatForm: document.querySelector("#assistantChatForm"),
  assistantQuestionInput: document.querySelector("#assistantQuestionInput"),
  assistantVoiceButton: document.querySelector("#assistantVoiceButton"),
  assistantHistoryList: document.querySelector("#assistantHistoryList"),
  reviewHint: document.querySelector("#reviewHint"),
  verificationFlow: document.querySelector("#verificationFlow"),
  documentSummary: document.querySelector("#documentSummary"),
  sourceTraceFile: document.querySelector("#sourceTraceFile"),
  sourceTraceDate: document.querySelector("#sourceTraceDate"),
  sourceTraceConfidence: document.querySelector("#sourceTraceConfidence"),
  sourceTraceStatus: document.querySelector("#sourceTraceStatus"),
  visitPrepBox: document.querySelector("#visitPrepBox"),
  warningsBox: document.querySelector("#warningsBox"),
  observationsWrap: document.querySelector("#observationsWrap"),
  observationsTable: document.querySelector("#observationsTable"),
  rawJson: document.querySelector("#rawJson"),
  documentPreviewDialog: document.querySelector("#documentPreviewDialog"),
  documentPreviewTitle: document.querySelector("#documentPreviewTitle"),
  documentPreviewBody: document.querySelector("#documentPreviewBody"),
  documentPreviewOpenLink: document.querySelector("#documentPreviewOpenLink"),
  documentPreviewCloseButton: document.querySelector("#documentPreviewCloseButton"),
  treatmentForm: document.querySelector("#treatmentForm"),
  treatmentName: document.querySelector("#treatmentName"),
  treatmentDose: document.querySelector("#treatmentDose"),
  treatmentDoctorNote: document.querySelector("#treatmentDoctorNote"),
  treatmentTime: document.querySelector("#treatmentTime"),
  treatmentStock: document.querySelector("#treatmentStock"),
  treatmentReminder: document.querySelector("#treatmentReminder"),
  treatmentList: document.querySelector("#treatmentList"),
  treatmentTotalCount: document.querySelector("#treatmentTotalCount"),
  treatmentTakenCount: document.querySelector("#treatmentTakenCount"),
  treatmentLowStockCount: document.querySelector("#treatmentLowStockCount"),
  treatmentNoteForm: document.querySelector("#treatmentNoteForm"),
  treatmentNote: document.querySelector("#treatmentNote"),
};

elements.uploadForm.addEventListener("submit", handleUpload);
elements.refreshButton.addEventListener("click", handleRefresh);
elements.reviewNextButton.addEventListener("click", toggleReviewQueue);
elements.sourceFileLink.addEventListener("click", () => openDocumentPreview(state.selectedId));
elements.reviewButton.addEventListener("click", handleReviewDocument);
elements.editDocumentTypeButton.addEventListener("click", handleEditDocumentType);
elements.editDocumentDateButton.addEventListener("click", handleEditDocumentDate);
elements.assistantFocusButton.addEventListener("click", handleAssistantAllScope);
elements.globalAssistantForm.addEventListener("submit", handleGlobalAssistantQuestion);
elements.assistantReportButton.addEventListener("click", () => createAssistantReport());
elements.assistantChatForm.addEventListener("submit", handleAssistantQuestion);
elements.documentPreviewCloseButton.addEventListener("click", closeDocumentPreview);
elements.documentPreviewDialog.addEventListener("click", (event) => {
  if (event.target === elements.documentPreviewDialog) {
    closeDocumentPreview();
  }
});
elements.documentPreviewDialog.addEventListener("close", () => {
  elements.documentPreviewBody.innerHTML = "";
});
elements.treatmentForm?.addEventListener("submit", handleTreatmentAdd);
elements.treatmentNoteForm?.addEventListener("submit", handleTreatmentNoteSave);
setupVoiceInput();
startTreatmentReminderLoop();

loadApp();

function readStoredSet(key) {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(key) || "[]");
    if (!Array.isArray(parsed)) {
      return new Set();
    }
    return new Set(parsed.filter((item) => typeof item === "string"));
  } catch {
    return new Set();
  }
}

function persistSet(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify([...value]));
  } catch {
    // UI state persistence is optional; the app must still work if storage is blocked.
  }
}

async function loadApp() {
  await Promise.all([loadSnapshot(), loadDocuments(), loadTreatmentPlan()]);
  renderTodayPanel();
}

async function handleRefresh() {
  setRefreshState(true);
  setStatus("Обновляю данные хранилища...");
  try {
    await Promise.all([loadApp(), delay(450)]);
    setStatus(`Данные обновлены: ${formatDate(new Date().toISOString())}.`);
  } catch (error) {
    setStatus(error.message);
  } finally {
    setRefreshState(false);
  }
}

async function loadSnapshot() {
  const snapshot = await fetchJson("/api/snapshot");
  state.snapshot = snapshot;
  elements.documentsCount.textContent = snapshot.documents_count ?? 0;
  elements.observationsCount.textContent = snapshot.observations_count ?? 0;
  elements.attentionCount.textContent = snapshot.attention_count ?? 0;
  elements.reviewCount.textContent = snapshot.needs_review_count ?? 0;
}

async function loadDocuments() {
  const payload = await fetchJson("/api/documents");
  state.documents = payload.documents || [];
  renderDocumentsList();

  if (state.selectedId) {
    const selected = state.documents.find((document) => document.id === state.selectedId);
    if (selected) {
      renderDocumentDetail(selected);
    } else {
      state.selectedId = null;
      renderEmptyDetail();
    }
  } else {
    renderEmptyDetail();
  }
}

async function handleUpload(event) {
  event.preventDefault();
  const file = elements.fileInput.files[0];
  if (!file) {
    setStatus("Выберите файл для загрузки.");
    return;
  }

  const submitButton = elements.uploadForm.querySelector("button[type='submit']");
  submitButton.disabled = true;
  setStatus("Загружаю и разбираю документ...");

  const formData = new FormData();
  formData.append("file", file);

  try {
    const response = await fetch("/api/documents", {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({ error: "Ошибка загрузки" }));
      throw new Error(error.error || "Ошибка загрузки");
    }
    const document = await response.json();
    setStatus("Документ загружен. Идет обработка...");
    elements.fileInput.value = "";
    state.selectedId = document.id;
    await loadApp();
    await waitForDocumentProcessing(document.id);
  } catch (error) {
    setStatus(error.message);
  } finally {
    submitButton.disabled = false;
  }
}

async function waitForDocumentProcessing(documentId) {
  const activeStatuses = new Set(["uploaded", "text_extracted"]);
  for (let attempt = 0; attempt < 20; attempt += 1) {
    await delay(700);
    const document = await fetchJson(`/api/documents/${encodeURIComponent(documentId)}`);
    replaceDocument(document);
    renderDocumentsList();
    renderDocumentDetail(document);
    await loadSnapshot();
    if (!activeStatuses.has(document.status)) {
      setStatus("Документ обработан. Пройдите блок “Проверка перед сохранением в историю”, исправьте неточности и подтвердите данные.");
      elements.documentDetail.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
  }
  setStatus("Документ сохранен. Обработка еще идет, обновите страницу чуть позже.");
}

function renderDocumentsList() {
  if (state.documents.length === 0) {
    renderStorageSelectionHint();
    elements.documentsList.innerHTML = `
      <div class="empty-state">
        <strong>Документов пока нет</strong>
        <span>Загрузите первый анализ или заключение.</span>
      </div>
    `;
    return;
  }

  renderStorageSelectionHint();
  elements.documentsList.innerHTML = "";
  const grouped = groupDocumentsByFolder(state.documents);

  for (const folder of FOLDERS) {
    const docs = grouped.get(folder.key) || [];
    const isExpanded = state.expandedFolders.has(folder.key);
    const section = window.document.createElement("section");
    section.className = "folder-section";
    section.innerHTML = `
      <button class="folder-heading" type="button" aria-expanded="${isExpanded}" data-folder-key="${escapeHtml(folder.key)}">
        <span class="folder-title">
          <span class="folder-chevron" aria-hidden="true">${isExpanded ? "⌄" : "›"}</span>
          <span class="folder-icon" aria-hidden="true"></span>
          <strong>${escapeHtml(folder.label)}</strong>
        </span>
        <span class="folder-count">${docs.length}</span>
      </button>
    `;

    const body = window.document.createElement("div");
    body.className = "folder-body";
    body.hidden = !isExpanded;

    if (docs.length === 0) {
      body.innerHTML = `<p class="folder-empty">Пока пусто</p>`;
    } else {
      for (const doc of sortDocumentsByMedicalDate(docs)) {
        const button = window.document.createElement("button");
        button.type = "button";
        button.className = [
          "document-item",
          doc.id === state.selectedId ? "active" : "",
          state.assistantSelectedIds.has(doc.id) ? "assistant-picked" : "",
        ]
          .filter(Boolean)
          .join(" ");
        button.innerHTML = `
          <strong>${escapeHtml(doc.original_filename)}</strong>
          <span>${escapeHtml(doc.analysis?.document_type_label || "Документ")}</span>
          <span class="${doc.analysis?.document_date ? "" : "date-missing"}">${escapeHtml(formatDocumentDateLabel(doc.analysis, "Дата документа не определена"))}</span>
        `;
        button.addEventListener("click", (event) => {
          if (event.detail >= 2) {
            openDocumentPreview(doc.id);
            return;
          }
          selectDocument(doc.id);
        });
        body.appendChild(button);
      }
    }

    section.appendChild(body);
    elements.documentsList.appendChild(section);
  }

  elements.documentsList.querySelectorAll("[data-folder-key]").forEach((button) => {
    button.addEventListener("click", () => toggleFolder(button.dataset.folderKey));
  });
}

function selectDocument(documentId) {
  state.selectedId = documentId;
  const document = state.documents.find((item) => item.id === documentId);
  if (document) {
    state.expandedFolders.add(getDocumentFolder(document).key);
    persistSet(UI_STORAGE_KEYS.expandedFolders, state.expandedFolders);
  }
  renderDocumentsList();
  if (document) {
    renderDocumentDetail(document);
    if (state.assistantStorageSelectionMode) {
      state.assistantStorageSelectionMode = false;
      setAssistantScope("document");
      focusAssistantInput();
      setStatus("Документ выбран из хранилища. Можно задать вопрос ассистенту по этому файлу.");
    }
  }
}

function toggleFolder(folderKey) {
  if (!folderKey) {
    return;
  }
  if (state.expandedFolders.has(folderKey)) {
    state.expandedFolders.delete(folderKey);
  } else {
    state.expandedFolders.add(folderKey);
  }
  persistSet(UI_STORAGE_KEYS.expandedFolders, state.expandedFolders);
  renderDocumentsList();
}

function renderEmptyDetail() {
  elements.emptyDetail.hidden = false;
  elements.documentDetail.hidden = true;
  elements.detailTitle.textContent = "Проверка выбранного документа";
  elements.detailSubtitle.textContent =
    "После загрузки система определяет тип, дату и папку. Если что-то неверно, исправьте здесь и подтвердите.";
  elements.sourceFileLink.hidden = true;
  renderAssistantSelectedDocument(null);
  updateAssistantContext();
  state.activeThreadId = null;
  state.activeObservationId = null;
  hideAssistantReport();
}

function renderDocumentDetail(document) {
  elements.emptyDetail.hidden = true;
  elements.documentDetail.hidden = false;
  hideInlineDocumentEditors();
  elements.detailTitle.textContent = buildDocumentDetailTitle(document);
  elements.detailSubtitle.textContent =
    "Служебная проверка данных: тип, дата, распознанный текст и показатели.";
  elements.sourceFileLink.hidden = true;

  const analysis = document.analysis || {};
  elements.documentType.textContent = analysis.document_type_label || "Неизвестно";
  elements.editDocumentTypeButton.textContent = analysis.document_type === "unknown" ? "Указать тип" : "Исправить тип";
  elements.documentFolder.textContent = getDocumentFolder(document).label;
  elements.documentDate.textContent = formatMedicalDate(analysis) || "не определена";
  elements.editDocumentDateButton.textContent = analysis.document_date ? "Исправить дату" : "Указать дату";
  elements.classificationConfidence.textContent = formatPercent(analysis.classification_confidence);
  elements.reviewStatus.textContent = document.status === "reviewed" ? "Подтверждено" : analysis.needs_user_review ? "Нужна проверка" : "Ок";
  elements.processingStatus.textContent = formatProcessingStatus(document.status);
  elements.reviewButton.disabled = document.status === "reviewed";
  elements.reviewButton.textContent = document.status === "reviewed" ? "Данные подтверждены" : "Подтвердить данные";
  elements.assistantReportButton.disabled = ["uploaded", "text_extracted"].includes(document.status);
  renderAssistantSelectedDocument(document);
  updateAssistantContext();
  elements.reviewHint.textContent =
    document.status === "reviewed"
      ? "Документ отмечен как проверенный пользователем."
      : "Подтверждайте только после проверки документа и показателей.";
  state.activeThreadId = null;
  state.activeObservationId = null;
  hideAssistantReport();
  elements.documentSummary.textContent = buildPatientDocumentSummary(document, analysis);
  renderSourceTrace(document, analysis);
  renderVisitPrep(analysis);

  renderWarnings(analysis.warnings || [], document.status);
  renderVerificationFlow(document, analysis);
  renderObservations(analysis.observations || []);
  elements.rawJson.textContent = JSON.stringify(document, null, 2);
  loadAssistantHistory(document.id);
}

function buildDocumentDetailTitle(document) {
  const analysis = document.analysis || {};
  const typeLabel = analysis.document_type_label || "Медицинский документ";
  const dateLabel = formatDocumentDateLabel(analysis, "");
  if (dateLabel) {
    return `${typeLabel} · ${dateLabel}`;
  }
  return typeLabel;
}

function buildPatientDocumentSummary(document, analysis) {
  const observations = analysis.observations || [];
  const abnormal = observations.filter((item) => ["high", "low"].includes(item.abnormal_flag));
  const hasText = Boolean((analysis.raw_text || analysis.text_preview || "").trim());

  if (abnormal.length) {
    const names = abnormal
      .slice(0, 4)
      .map((item) => item.name)
      .filter(Boolean)
      .join(", ");
    return `Есть показатели вне референса: ${names}. Нажмите «Объяснить документ», чтобы получить короткое резюме простым языком.`;
  }
  if (observations.length) {
    return `Найдено ${observations.length} показателей. Явные выходы за референсы не выделены; для объяснения смысла нажмите «Объяснить документ».`;
  }
  if (hasText) {
    return "Документ прочитан. Нажмите «Объяснить документ», чтобы получить короткое медицинское резюме и вопросы врачу.";
  }
  if (["uploaded", "text_extracted"].includes(document.status)) {
    return "Документ сохранен и еще обрабатывается. Обновите данные через несколько секунд.";
  }
  return "Документ сохранен. Если текст не появился, откройте оригинал или запустите объяснение после повторного распознавания.";
}

async function createAssistantReport(question, observationId = null) {
  const document = state.documents.find((item) => item.id === state.selectedId);
  if (!document) {
    setStatus("Выберите документ, который хотите обсудить с ассистентом.");
    return;
  }
  if (["uploaded", "text_extracted"].includes(document.status)) {
    setStatus("Документ еще обрабатывается. Обновите карточку чуть позже.");
    return;
  }

  elements.assistantReportButton.disabled = true;
  setStatus(question ? "Готовлю ответ ассистента на уточняющий вопрос..." : "Готовлю безопасную выжимку ассистента по документу...");
  try {
    const payload =
      question && state.activeThreadId && !observationId
        ? await fetchJson(`/api/assistant/threads/${encodeURIComponent(state.activeThreadId)}/messages`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question }),
          })
        : await fetchJson(`/api/documents/${encodeURIComponent(document.id)}/threads`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question: question || null, observation_id: observationId }),
          });
    state.activeThreadId = payload.thread?.id || state.activeThreadId;
    state.activeObservationId = payload.thread?.observation_id || observationId || null;
    showAssistantReport(payload.report, payload.assistant_message?.created_at);
    renderAssistantHistory(payload.thread ? [payload.thread] : []);
    await loadAssistantHistory(document.id);
    setStatus(question ? "Ассистент ответил на уточняющий вопрос." : "Ассистент подготовил выжимку по документу.");
  } catch (error) {
    setStatus(error.message);
  } finally {
    elements.assistantReportButton.disabled = false;
  }
}

async function handleAssistantQuestion(event) {
  event.preventDefault();
  const question = elements.assistantQuestionInput.value.trim();
  if (!question) {
    setStatus("Напишите уточняющий вопрос по выбранному документу.");
    return;
  }
  setFormSubmitting(elements.assistantChatForm, true);
  elements.assistantQuestionInput.value = "";
  try {
    await createAssistantReport(question);
  } finally {
    setFormSubmitting(elements.assistantChatForm, false);
  }
}

async function handleGlobalAssistantQuestion(event) {
  event.preventDefault();
  const question = elements.globalAssistantInput.value.trim();
  if (!question) {
    setStatus("Напишите вопрос ассистенту.");
    return;
  }
  setFormSubmitting(elements.globalAssistantForm, true);
  elements.globalAssistantInput.value = "";
  try {
    await createGeneralHealthAssistantReport(question);
  } finally {
    setFormSubmitting(elements.globalAssistantForm, false);
  }
}

function setupVoiceInput() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  attachVoiceInput(SpeechRecognition, elements.globalVoiceButton, elements.globalAssistantInput, "общего вопроса по здоровью");
  attachVoiceInput(SpeechRecognition, elements.assistantVoiceButton, elements.assistantQuestionInput, "уточняющего вопроса");
}

function focusAssistantInput() {
  elements.globalAssistantInput.scrollIntoView({ behavior: "smooth", block: "center" });
  elements.globalAssistantInput.focus();
}

function attachVoiceInput(SpeechRecognition, button, input, label) {
  if (!button || !input || button.dataset.voiceReady === "true") {
    return;
  }
  if (!SpeechRecognition) {
    button.disabled = true;
    button.setAttribute("aria-label", "Голосовой ввод недоступен");
    button.title = "В этом браузере нет встроенного распознавания речи.";
    return;
  }

  button.dataset.voiceReady = "true";
  button.dataset.idleLabel = button.getAttribute("aria-label") || "Задать вопрос голосом";
  button.title = `Нажмите и продиктуйте текст ${label}.`;
  button.addEventListener("click", (event) => {
    event.preventDefault();
    startVoiceInput({ SpeechRecognition, button, input, label });
  });
}

async function startVoiceInput({ SpeechRecognition, button, input, label }) {
  if (button.classList.contains("listening")) {
    return;
  }

  const hasMicrophoneAccess = await requestMicrophoneAccess();
  if (!hasMicrophoneAccess) {
    return;
  }

  const recognition = new SpeechRecognition();
  recognition.lang = "ru-RU";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  button.classList.add("listening");
  button.setAttribute("aria-label", "Идет запись голоса");
  setStatus(`Слушаю голос для ${label}. Распознавание выполняет браузер; перед отправкой проверьте текст.`);

  recognition.onresult = (event) => {
    const transcript = Array.from(event.results)
      .map((result) => result[0]?.transcript || "")
      .join(" ")
      .trim();
    if (transcript) {
      input.value = input.value ? `${input.value} ${transcript}` : transcript;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.focus();
      setStatus("Голос распознан. Проверьте текст и нажмите “Спросить”.");
    }
  };

  recognition.onerror = (event) => {
    const messages = {
      "not-allowed": "Браузер не дал доступ к микрофону. Разрешите микрофон для 127.0.0.1 и попробуйте снова.",
      "service-not-allowed": "Браузер заблокировал сервис распознавания речи. Можно ввести вопрос текстом.",
      "no-speech": "Речь не распознана. Нажмите микрофон и попробуйте сказать вопрос еще раз.",
      "audio-capture": "Микрофон не найден или занят другим приложением.",
      network: "Браузерный сервис распознавания речи недоступен по сети.",
    };
    setStatus(messages[event.error] || "Не удалось распознать голос. Можно ввести вопрос текстом.");
  };

  recognition.onend = () => {
    button.classList.remove("listening");
    button.setAttribute("aria-label", button.dataset.idleLabel || "Задать вопрос голосом");
  };

  try {
    recognition.start();
  } catch (error) {
    button.classList.remove("listening");
    button.setAttribute("aria-label", button.dataset.idleLabel || "Задать вопрос голосом");
    setStatus("Голосовой ввод уже запущен или недоступен в этом браузере.");
  }
}

async function requestMicrophoneAccess() {
  if (!navigator.mediaDevices?.getUserMedia) {
    setStatus("Браузер не поддерживает прямой доступ к микрофону. Введите вопрос текстом или откройте приложение в Chrome.");
    return false;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    stream.getTracks().forEach((track) => track.stop());
    return true;
  } catch (error) {
    const name = error?.name || "";
    if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
      setStatus(
        "Микрофон заблокирован. Включите доступ Chrome к микрофону в macOS: Системные настройки -> Конфиденциальность и безопасность -> Микрофон, затем обновите страницу.",
      );
      return false;
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError") {
      setStatus("Микрофон не найден. Подключите микрофон или проверьте выбранное устройство ввода в настройках macOS.");
      return false;
    }
    if (name === "NotReadableError" || name === "TrackStartError") {
      setStatus("Микрофон занят другим приложением или недоступен. Закройте другие приложения, использующие микрофон, и попробуйте снова.");
      return false;
    }
    setStatus("Не удалось получить доступ к микрофону. Проверьте разрешения Chrome и попробуйте снова.");
    return false;
  }
}

async function createGeneralHealthAssistantReport(question) {
  const autoIncludeDocuments = shouldUseStorageForQuestion(question);
  const includeDocuments = Boolean(elements.generalIncludeDocuments?.checked) || autoIncludeDocuments;
  setStatus(
    includeDocuments
      ? "Ассистент готовит ответ с учетом документов из хранилища..."
      : "Ассистент готовит общий ответ по здоровью...",
  );
  try {
    const payload = await fetchJson("/api/assistant/general", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: question || null, include_documents: includeDocuments }),
    });
    showAssistantReport(payload.report, payload.assistant_message?.created_at);
    setStatus(
      includeDocuments
        ? "Ассистент подготовил ответ с учетом документов из хранилища."
        : "Ассистент подготовил общий ответ.",
    );
  } catch (error) {
    setStatus(error.message);
  }
}

function shouldUseStorageForQuestion(question) {
  const lowered = String(question || "").toLowerCase();
  const personalTerms = ["у меня", "мои ", "моих ", "мой ", "моя ", "мое ", "изучи", "посмотри мои"];
  const medicalDataTerms = [
    "анализ",
    "кров",
    "желез",
    "феррит",
    "гемоглоб",
    "мрт",
    "узи",
    "показател",
    "документ",
    "заключен",
  ];
  return personalTerms.some((term) => lowered.includes(term)) && medicalDataTerms.some((term) => lowered.includes(term));
}

async function createSelectedDocumentsAssistantReport(question) {
  const selectedDocuments = getAssistantSelectedDocuments();
  if (selectedDocuments.length === 0) {
    startAssistantStorageSelection();
    setStatus("Выберите один или несколько документов справа в хранилище.");
    return;
  }

  setStatus(
    question
      ? "Ассистент анализирует выбранные документы по вопросу..."
      : "Ассистент готовит обзор по выбранным документам...",
  );
  try {
    const payload = await fetchJson("/api/assistant/selected", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        document_ids: selectedDocuments.map((document) => document.id),
        question: question || null,
      }),
    });
    showAssistantReport(payload.report, payload.assistant_message?.created_at);
    setStatus(`Ассистент подготовил ответ по выбранным документам: ${selectedDocuments.length}.`);
  } catch (error) {
    setStatus(error.message);
  }
}

function setAssistantScope(scope) {
  state.assistantScope = scope;
  if (scope === "all") {
    state.assistantStorageSelectionMode = false;
  }
  elements.assistantAllDataBlock?.classList.toggle("active", scope === "all");
  elements.assistantSelectedDocument?.classList.toggle("active", scope === "document");
  updateAssistantContext();
}

function handleAssistantAllScope() {
  setAssistantScope("all");
  focusAssistantInput();
}

function handleAssistantDocumentScope() {
  setAssistantScope("document");
  if (state.assistantSelectedIds.size > 0) {
    focusSelectedAssistantInput();
    return;
  }
  startAssistantStorageSelection();
}

function updateAssistantContext() {
  elements.assistantContextLabel.textContent =
    "Можно задать общий вопрос о здоровье, образе жизни, симптомах или подготовке к врачу.";
  elements.globalAssistantInput.placeholder =
    state.assistantScope === "document"
      ? "Например: сравни выбранные документы и объясни простым языком"
      : "Например: как подготовиться к приему врача?";
}

function renderAssistantSelectedDocument(document) {
  const selectedDocuments = getAssistantSelectedDocuments();
  const hasSelection = selectedDocuments.length > 0;
  elements.assistantSelectedDocument.classList.toggle("empty", !hasSelection);
  elements.assistantSelectedDocument.classList.toggle("active", state.assistantScope === "document");
  elements.assistantSelectedDocument.innerHTML = `
    <div>
      <p class="eyebrow">AI-помощник</p>
      <h2>Объяснить выбранный документ</h2>
      <p class="section-copy">${
        hasSelection
          ? `Выбрано документов: ${selectedDocuments.length}. Ассистент объяснит только эти файлы.`
          : "Нажмите “Выбрать документы”: список откроется прямо здесь. Также можно кликать по файлам в правом хранилище."
      }</p>
      <div class="assistant-document-card">
        <div class="assistant-document-card-heading">
          <span class="field-label">Документы для объяснения</span>
          <strong>${hasSelection ? `${selectedDocuments.length} выбрано` : "ничего не выбрано"}</strong>
        </div>
        ${renderAssistantSelectedDocumentList(selectedDocuments)}
        ${state.assistantStorageSelectionMode ? renderAssistantDocumentPicker() : ""}
        <div class="assistant-selected-actions">
          <button class="secondary-button assistant-storage-button" type="button" data-select-from-storage>
            ${state.assistantStorageSelectionMode ? "Готово" : "Выбрать документы"}
          </button>
          ${
            hasSelection
              ? '<button class="text-button clear-selection-button" type="button" data-clear-selected-documents>Снять выбор</button>'
              : ""
          }
          ${
            selectedDocuments.length === 1
              ? '<button class="text-button" type="button" data-open-selected-original>Открыть оригинал</button>'
              : ""
          }
        </div>
      </div>
      <form class="assistant-card-form" data-selected-assistant-form>
        <div class="voice-input-shell">
          <input
            data-selected-assistant-input
            type="text"
            maxlength="500"
            placeholder="Например: объясни выбранный документ простым языком"
          />
          <button class="voice-button" data-selected-voice-button type="button" aria-label="Задать вопрос голосом по выбранным документам">
            <span class="mic-icon" aria-hidden="true"></span>
          </button>
        </div>
        <button class="primary-button" type="submit">Объяснить</button>
      </form>
    </div>
    <button class="assistant-identity" type="button" data-document-scope-action>
      ${assistantCharacterMarkup()}
      <div>
        <span>${hasSelection ? "Объяснить документ" : "Выбрать документы"}</span>
      </div>
    </button>
  `;
  elements.assistantSelectedDocument
    .querySelector("[data-document-scope-action]")
    ?.addEventListener("click", async () => {
      if (hasSelection) {
        await createSelectedDocumentsAssistantReport(null);
        return;
      }
      handleAssistantDocumentScope();
    });
  elements.assistantSelectedDocument
    .querySelector("[data-select-from-storage]")
    ?.addEventListener("click", toggleAssistantStorageSelection);
  elements.assistantSelectedDocument
    .querySelector("[data-clear-selected-documents]")
    ?.addEventListener("click", clearAssistantSelectedDocuments);
  elements.assistantSelectedDocument
    .querySelector("[data-open-selected-original]")
    ?.addEventListener("click", () => openDocumentPreview(selectedDocuments[0]?.id));
  elements.assistantSelectedDocument.querySelectorAll("[data-remove-selected-document]").forEach((button) => {
    button.addEventListener("click", () => toggleAssistantSelectedDocument(button.dataset.removeSelectedDocument));
  });
  elements.assistantSelectedDocument.querySelectorAll("[data-picker-document-id]").forEach((button) => {
    button.addEventListener("click", () => toggleAssistantSelectedDocument(button.dataset.pickerDocumentId));
  });
  elements.assistantSelectedDocument.querySelectorAll("[data-picker-folder-toggle]").forEach((toggle) => {
    toggle.addEventListener("change", () => {
      if (toggle.checked) {
        state.assistantPickerExpandedFolders.add(toggle.dataset.pickerFolderToggle);
      } else {
        state.assistantPickerExpandedFolders.delete(toggle.dataset.pickerFolderToggle);
      }
      persistSet(UI_STORAGE_KEYS.assistantPickerExpandedFolders, state.assistantPickerExpandedFolders);
    });
  });
  const selectedForm = elements.assistantSelectedDocument.querySelector("[data-selected-assistant-form]");
  const selectedInput = elements.assistantSelectedDocument.querySelector("[data-selected-assistant-input]");
  const selectedVoiceButton = elements.assistantSelectedDocument.querySelector("[data-selected-voice-button]");
  selectedForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = selectedInput?.value.trim() || "";
    setFormSubmitting(selectedForm, true);
    if (selectedInput) {
      selectedInput.value = "";
    }
    try {
      await createSelectedDocumentsAssistantReport(question || null);
    } finally {
      setFormSubmitting(selectedForm, false);
    }
  });
  attachVoiceInput(
    window.SpeechRecognition || window.webkitSpeechRecognition,
    selectedVoiceButton,
    selectedInput,
    "вопроса по выбранным документам",
  );
}

function renderAssistantSelectedDocumentList(documents) {
  if (documents.length === 0) {
    return `<p class="assistant-selected-empty">Документы пока не выбраны. Нажмите “Выбрать документы” и отметьте нужные файлы.</p>`;
  }
  return `
    <div class="assistant-selected-list">
      ${documents
        .map((document) => {
          const analysis = document.analysis || {};
          return `
            <span class="assistant-selected-chip">
              <span>
                <strong>${escapeHtml(document.original_filename || "Документ")}</strong>
                <small>${escapeHtml(analysis.document_type_label || "Медицинский документ")} · ${escapeHtml(formatDocumentDateLabel(analysis, "дата не определена"))}</small>
              </span>
              <button type="button" aria-label="Убрать документ" data-remove-selected-document="${escapeHtml(document.id)}">×</button>
            </span>
          `;
        })
        .join("")}
    </div>
  `;
}

function renderAssistantDocumentPicker() {
  if (state.documents.length === 0) {
    return `
      <div class="assistant-document-picker">
        <strong>В хранилище пока нет документов</strong>
        <span>Сначала загрузите медицинский документ выше.</span>
      </div>
    `;
  }
  const grouped = groupDocumentsByFolder(state.documents);
  return `
    <div class="assistant-document-picker" aria-label="Выбор документов для объяснения">
      <div class="assistant-document-picker-heading">
        <strong>Выберите документы из хранилища</strong>
        <span>Выбор происходит здесь, внутри блока ассистента. Выбрано: ${state.assistantSelectedIds.size}</span>
      </div>
      <div class="assistant-document-picker-folders">
        ${FOLDERS.map((folder) => renderAssistantDocumentPickerFolder(folder, grouped.get(folder.key) || [])).join("")}
      </div>
      <p>Правое хранилище остается отдельным просмотром документов. Для объяснения выбирайте файлы в этом списке.</p>
    </div>
  `;
}

function renderAssistantDocumentPickerFolder(folder, documents) {
  if (documents.length === 0) {
    return "";
  }
  const selectedCount = documents.filter((document) => state.assistantSelectedIds.has(document.id)).length;
  const isExpanded = state.assistantPickerExpandedFolders.has(folder.key) || selectedCount > 0;
  const toggleId = `assistant-picker-folder-${folder.key}`;
  return `
    <section class="assistant-picker-folder">
      <input
        class="assistant-picker-toggle"
        id="${escapeHtml(toggleId)}"
        type="checkbox"
        data-picker-folder-toggle="${escapeHtml(folder.key)}"
        ${isExpanded ? "checked" : ""}
      />
      <label class="assistant-picker-folder-heading" for="${escapeHtml(toggleId)}">
        <span>
          <span class="folder-chevron" aria-hidden="true"></span>
          <strong>${escapeHtml(folder.label)}</strong>
        </span>
        <small>${selectedCount > 0 ? `${selectedCount} выбрано / ` : ""}${documents.length}</small>
      </label>
      <div class="assistant-document-picker-list">
        ${sortDocumentsByMedicalDate(documents)
          .map((document) => {
            const analysis = document.analysis || {};
            const picked = state.assistantSelectedIds.has(document.id);
            return `
              <button class="assistant-document-picker-item ${picked ? "picked" : ""}" type="button" data-picker-document-id="${escapeHtml(document.id)}" aria-pressed="${picked ? "true" : "false"}">
                <span class="assistant-picker-check" aria-hidden="true">${picked ? "✓" : ""}</span>
                <span>
                  <strong>${escapeHtml(document.original_filename || "Документ")}</strong>
                  <small>${escapeHtml(analysis.document_type_label || "Медицинский документ")} · ${escapeHtml(formatDocumentDateLabel(analysis, "дата не определена"))}</small>
                </span>
              </button>
            `;
          })
          .join("")}
      </div>
    </section>
  `;
}

function getAssistantSelectedDocuments() {
  return state.documents.filter((document) => state.assistantSelectedIds.has(document.id));
}

function toggleAssistantSelectedDocument(documentId) {
  if (!documentId) {
    return;
  }
  const document = state.documents.find((item) => item.id === documentId);
  if (!document) {
    return;
  }
  if (state.assistantSelectedIds.has(documentId)) {
    state.assistantSelectedIds.delete(documentId);
  } else {
    state.assistantSelectedIds.add(documentId);
  }
  state.selectedId = documentId;
  state.assistantPickerExpandedFolders.add(getDocumentFolder(document).key);
  persistSet(UI_STORAGE_KEYS.assistantPickerExpandedFolders, state.assistantPickerExpandedFolders);
  renderDocumentsList();
  renderDocumentDetail(document);
  setAssistantScope("document");
  renderAssistantSelectedDocument(document);
  const count = state.assistantSelectedIds.size;
  setStatus(
    count > 0
      ? `Выбрано документов для ассистента: ${count}. Можно выбрать еще или задать вопрос.`
      : "Документы для ассистента очищены. Раскройте раздел в левом списке и выберите один или несколько файлов.",
  );
}

function clearAssistantSelectedDocuments() {
  state.assistantSelectedIds.clear();
  state.assistantStorageSelectionMode = false;
  state.assistantPickerExpandedFolders.clear();
  persistSet(UI_STORAGE_KEYS.assistantPickerExpandedFolders, state.assistantPickerExpandedFolders);
  renderDocumentsList();
  renderAssistantSelectedDocument(state.documents.find((item) => item.id === state.selectedId) || null);
  setStatus("Выбор документов для ассистента очищен.");
}

function renderStorageSelectionHint() {
  if (!elements.storageSelectionHint) {
    return;
  }
  elements.storageSelectionHint.hidden = true;
  elements.storageSelectionHint.innerHTML = "";
  elements.sideColumn?.classList.remove("selection-active");
}

function toggleAssistantStorageSelection() {
  if (state.assistantStorageSelectionMode) {
    state.assistantStorageSelectionMode = false;
    renderDocumentsList();
    renderAssistantSelectedDocument(state.documents.find((item) => item.id === state.selectedId) || null);
    focusSelectedAssistantInput();
    return;
  }
  startAssistantStorageSelection();
}

function focusSelectedAssistantInput() {
  const input = elements.assistantSelectedDocument.querySelector("[data-selected-assistant-input]");
  (input || elements.assistantSelectedDocument).scrollIntoView({ behavior: "smooth", block: "center" });
  input?.focus();
}

function assistantCharacterMarkup() {
  return `
    <div class="assistant-character">
      <span class="assistant-character-shadow"></span>
      <span class="assistant-character-body"></span>
      <span class="assistant-character-head"></span>
      <span class="assistant-character-hair"></span>
      <span class="assistant-character-eye left"></span>
      <span class="assistant-character-eye right"></span>
      <span class="assistant-character-smile"></span>
      <span class="assistant-character-badge"></span>
      <span class="assistant-character-pulse"></span>
    </div>
  `;
}

function startAssistantStorageSelection() {
  state.assistantStorageSelectionMode = true;
  setAssistantScope("document");
  state.assistantPickerExpandedFolders.clear();
  persistSet(UI_STORAGE_KEYS.assistantPickerExpandedFolders, state.assistantPickerExpandedFolders);
  renderAssistantSelectedDocument(state.documents.find((item) => item.id === state.selectedId) || null);
  elements.assistantSelectedDocument.scrollIntoView({ behavior: "smooth", block: "center" });
  setStatus("Открыл выбор документов внутри блока ассистента. Раскройте нужный раздел слева и отметьте файлы.");
}

async function loadAssistantHistory(documentId) {
  if (!documentId || documentId !== state.selectedId) {
    return;
  }
  try {
    const payload = await fetchJson(`/api/documents/${encodeURIComponent(documentId)}/threads`);
    const threads = payload.threads || [];
    renderAssistantHistory(threads);
    if (threads.length > 0 && elements.assistantReportBox.hidden) {
      const latest = threads[0];
      state.activeThreadId = latest.id;
      state.activeObservationId = latest.observation_id || null;
      showAssistantReportFromThread(latest, { scroll: false });
      renderAssistantHistory(threads);
    }
  } catch (error) {
    elements.assistantHistoryList.innerHTML = `<p class="assistant-history-empty">${escapeHtml(error.message)}</p>`;
  }
}

function showAssistantReportFromThread(thread, options = {}) {
  const assistantMessages = (thread.messages || []).filter((item) => item.role === "assistant");
  const latest = assistantMessages[assistantMessages.length - 1];
  const report = latest?.metadata?.report;
  if (report) {
    showAssistantReport(report, latest.created_at, options);
    return;
  }
  elements.assistantReportContent.innerHTML = renderAssistantSection("Ответ ассистента", latest?.content || "Ответ пока недоступен.");
  elements.assistantReportBox.hidden = false;
}

function showAssistantReport(report, createdAt, options = {}) {
  const sections = report?.sections || {};
  const question = report?.question;
  const primaryAnswer = getPrimaryAssistantAnswer(report);
  elements.assistantReportContent.innerHTML = `
    <div class="assistant-report-meta">
      <span>Создано: ${escapeHtml(formatDate(createdAt) || "только что")}</span>
      <span>Режим: без диагноза и без назначения лечения</span>
    </div>
    ${question ? renderAssistantSection("Ваш вопрос", question, { compact: true }) : ""}
    ${renderAssistantSection("Что это значит", primaryAnswer, { kind: "primary" })}
    ${renderAssistantSection("Что обсудить с врачом", sections.doctor_questions, { kind: "doctor" })}
  `;
  elements.assistantReportBox.hidden = false;
  const shouldScroll = options.scroll !== false;
  if (shouldScroll) {
    elements.assistantReportBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
}

function getPrimaryAssistantAnswer(report) {
  const sections = report?.sections || {};
  const mode = report?.mode || "";
  if (mode.includes("selected_documents")) {
    return sections.patient_conclusion || sections.patient_summary || sections.question_response || sections.short;
  }
  return sections.question_response || sections.patient_conclusion || sections.patient_summary || sections.short;
}

function hideAssistantReport() {
  elements.assistantReportContent.innerHTML = "";
  elements.assistantHistoryList.innerHTML = "";
  elements.assistantQuestionInput.value = "";
  elements.assistantReportBox.hidden = true;
}

function renderAssistantHistory(threads) {
  if (!threads.length) {
    elements.assistantHistoryList.innerHTML = `<p class="assistant-history-empty">По этому документу пока нет сохраненных ответов ассистента.</p>`;
    return;
  }
  elements.assistantHistoryList.innerHTML = threads
    .map((item) => {
      const messages = item.messages || [];
      const latestAssistant = [...messages].reverse().find((message) => message.role === "assistant");
      const latestUser = [...messages].reverse().find((message) => message.role === "user");
      const short = latestAssistant?.metadata?.report?.sections?.short || latestAssistant?.content || "Ответ ассистента";
      const title = latestUser?.content || item.title || "Обсуждение документа";
      return `
        <button class="assistant-history-item" type="button" data-thread-id="${escapeHtml(item.id)}">
          <strong>${escapeHtml(title)}</strong>
          <span>${escapeHtml(formatDate(item.updated_at) || "")}</span>
          <small>${escapeHtml(short)}</small>
        </button>
      `;
    })
    .join("");
  elements.assistantHistoryList.querySelectorAll("[data-thread-id]").forEach((button) => {
    button.addEventListener("click", () => {
      const thread = threads.find((item) => item.id === button.dataset.threadId);
      if (thread) {
        state.activeThreadId = thread.id;
        state.activeObservationId = thread.observation_id || null;
        showAssistantReportFromThread(thread);
      }
    });
  });
}

function renderAssistantSection(title, content, options = {}) {
  if (!content || (Array.isArray(content) && content.length === 0)) {
    return "";
  }
  const body = Array.isArray(content)
    ? `<ul>${content.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
    : `<p>${escapeHtml(content)}</p>`;
  const compactClass = options.compact ? " assistant-section-compact" : "";
  const kindClass = options.kind ? ` assistant-section-${escapeHtml(options.kind)}` : "";
  if (options.collapsed) {
    return `
      <details class="assistant-section assistant-section-collapsible${compactClass}${kindClass}">
        <summary><span>${escapeHtml(title)}</span></summary>
        <div class="assistant-section-body">${body}</div>
      </details>
    `;
  }
  const heading = `<h3>${escapeHtml(title)}</h3>`;
  if (Array.isArray(content)) {
    return `
      <section class="assistant-section${compactClass}${kindClass}">
        ${heading}
        ${body}
      </section>
    `;
  }
  return `
    <section class="assistant-section${compactClass}${kindClass}">
      ${heading}
      ${body}
    </section>
  `;
}

function renderTodayPanel() {
  const documents = state.documents;
  const snapshot = state.snapshot || {};
  const needsReview = documents.filter(needsHumanReview);
  const abnormalObservations = documents.flatMap((document) =>
    (document.analysis?.observations || []).filter((item) => ["high", "low"].includes(item.abnormal_flag))
  );
  const latestDocument = sortDocumentsByMedicalDate(documents)[0];

  if (documents.length === 0) {
    elements.todaySummary.textContent = "Начните с одного анализа, заключения или выписки. После загрузки здесь появится короткая карта внимания.";
    renderNextSteps([
      "Загрузить первый медицинский документ.",
      "Проверить распознанные дату, тип документа и показатели.",
      "После проверки подготовить вопросы врачу по документу.",
    ]);
    elements.reviewNextButton.disabled = true;
    state.reviewQueueOpen = false;
    renderReviewQueue([]);
    return;
  }

  elements.reviewNextButton.disabled = needsReview.length === 0;
  elements.reviewNextButton.textContent = needsReview.length > 0 ? `Документы на проверку (${needsReview.length})` : "Все проверено";
  if (needsReview.length === 0) {
    state.reviewQueueOpen = false;
  }
  renderReviewQueue(needsReview);

  if (needsReview.length > 0) {
    elements.todaySummary.textContent = `${needsReview.length} ${pluralize(needsReview.length, "документ требует", "документа требуют", "документов требуют")} ручной проверки перед выводами.`;
  } else if (abnormalObservations.length > 0) {
    elements.todaySummary.textContent = `${abnormalObservations.length} ${pluralize(abnormalObservations.length, "показатель вне", "показателя вне", "показателей вне")} референса. Это не диагноз, но повод подготовить вопросы врачу.`;
  } else {
    elements.todaySummary.textContent = "Критичных задач по хранилищу сейчас не видно. Продолжайте добавлять новые документы и сверять динамику.";
  }

  const steps = [];
  if (needsReview.length > 0) {
    steps.push(`Проверить распознавание: ${needsReview[0].original_filename}.`);
  }
  if (abnormalObservations.length > 0) {
    steps.push(`Обсудить с врачом показатель: ${abnormalObservations[0].name}.`);
  }
  if (latestDocument) {
    steps.push(`Открыть последний документ: ${latestDocument.original_filename}.`);
  }
  if ((snapshot.documents_count ?? 0) > 0) {
    steps.push("Держать оригиналы и подтвержденные данные вместе, чтобы врач видел источник каждого вывода.");
  }
  renderNextSteps(steps.slice(0, 4));
}

function renderNextSteps(steps) {
  elements.nextStepsList.innerHTML = steps.map((step) => `<li>${escapeHtml(step)}</li>`).join("");
}

function toggleReviewQueue() {
  const needsReview = state.documents.filter(needsHumanReview);
  if (needsReview.length === 0) {
    setStatus("Сейчас нет документов, требующих проверки.");
    return;
  }
  state.reviewQueueOpen = !state.reviewQueueOpen;
  renderReviewQueue(needsReview);
}

function renderReviewQueue(documents) {
  elements.reviewNextButton.setAttribute("aria-expanded", state.reviewQueueOpen ? "true" : "false");
  elements.reviewQueuePanel.hidden = !state.reviewQueueOpen;
  if (!state.reviewQueueOpen) {
    elements.reviewQueuePanel.innerHTML = "";
    return;
  }
  if (documents.length === 0) {
    elements.reviewQueuePanel.innerHTML = `
      <p class="review-queue-empty">Все документы проверены.</p>
    `;
    return;
  }
  elements.reviewQueuePanel.innerHTML = `
    <div class="review-queue-heading">
      <strong>Нужно проверить</strong>
      <small>${documents.length} ${pluralize(documents.length, "документ", "документа", "документов")}</small>
    </div>
    <div class="review-queue-list">
      ${sortDocumentsByMedicalDate(documents)
        .slice(0, 12)
        .map((document) => renderReviewQueueItem(document))
        .join("")}
    </div>
  `;
  elements.reviewQueuePanel.querySelectorAll("[data-review-document-id]").forEach((button) => {
    button.addEventListener("click", () => openReviewDocument(button.dataset.reviewDocumentId));
  });
}

function renderReviewQueueItem(document) {
  const analysis = document.analysis || {};
  const warningsCount = (analysis.warnings || []).length;
  const folder = getDocumentFolder(document);
  const reason = warningsCount > 0 ? `${warningsCount} ${pluralize(warningsCount, "предупреждение", "предупреждения", "предупреждений")}` : "нужна сверка данных";
  return `
    <button class="review-queue-item" type="button" data-review-document-id="${escapeHtml(document.id)}">
      <strong>${escapeHtml(document.original_filename || "Документ")}</strong>
      <span>${escapeHtml(folder.label)} · ${escapeHtml(formatDocumentDateLabel(analysis, "дата не определена"))}</span>
      <small>${escapeHtml(reason)}</small>
    </button>
  `;
}

function openReviewDocument(documentId) {
  const document = state.documents.find((item) => item.id === documentId);
  if (!document) {
    setStatus("Не удалось найти документ для проверки.");
    return;
  }
  state.selectedId = document.id;
  renderDocumentsList();
  renderDocumentDetail(document);
  state.reviewQueueOpen = false;
  renderReviewQueue(state.documents.filter(needsHumanReview));
  setStatus(`Открыт документ для проверки: ${document.original_filename}. Проверьте дату, тип, показатели и нажмите “Подтвердить данные”, если все верно.`);
  elements.documentDetail.scrollIntoView({ behavior: "smooth", block: "start" });
}

function openDocumentPreview(documentId) {
  const document = state.documents.find((item) => item.id === documentId);
  if (!document) {
    setStatus("Не удалось найти документ для предпросмотра.");
    return;
  }
  const url = `/api/documents/${encodeURIComponent(document.id)}/file`;
  elements.documentPreviewTitle.textContent = document.original_filename || "Документ";
  elements.documentPreviewOpenLink.href = url;
  elements.documentPreviewBody.innerHTML = renderDocumentPreviewBody(document, url);
  if (typeof elements.documentPreviewDialog.showModal === "function") {
    elements.documentPreviewDialog.showModal();
  } else {
    elements.documentPreviewDialog.setAttribute("open", "");
  }
}

function closeDocumentPreview() {
  if (elements.documentPreviewDialog.open && typeof elements.documentPreviewDialog.close === "function") {
    elements.documentPreviewDialog.close();
  } else {
    elements.documentPreviewDialog.removeAttribute("open");
    elements.documentPreviewBody.innerHTML = "";
  }
}

function renderDocumentPreviewBody(document, url) {
  const contentType = (document.content_type || "").toLowerCase();
  const filename = (document.original_filename || "").toLowerCase();
  const safeUrl = escapeHtml(url);
  const safeName = escapeHtml(document.original_filename || "документ");
  if (contentType.startsWith("image/") || /\.(jpg|jpeg|png|gif|webp)$/i.test(filename)) {
    return `<img class="document-preview-image" src="${safeUrl}" alt="Оригинал документа: ${safeName}" />`;
  }
  if (contentType === "application/pdf" || filename.endsWith(".pdf")) {
    return `<iframe class="document-preview-frame" src="${safeUrl}" title="Предпросмотр PDF: ${safeName}"></iframe>`;
  }
  if (contentType.startsWith("text/") || /\.(txt|md)$/i.test(filename)) {
    return `<iframe class="document-preview-frame" src="${safeUrl}" title="Предпросмотр текста: ${safeName}"></iframe>`;
  }
  return `
    <div class="document-preview-fallback">
      <strong>Предпросмотр этого формата недоступен в браузере.</strong>
      <span>Откройте оригинал в новой вкладке или скачайте файл.</span>
    </div>
  `;
}

function needsHumanReview(document) {
  if (document.status === "reviewed") {
    return false;
  }
  const analysis = document.analysis || {};
  return analysis.needs_user_review || (analysis.warnings || []).length > 0;
}

function renderSourceTrace(document, analysis) {
  elements.sourceTraceFile.textContent = document.original_filename || "нет данных";
  elements.sourceTraceDate.textContent = formatDocumentDateLabel(analysis, "не определена");
  elements.sourceTraceConfidence.textContent = formatPercent(analysis.classification_confidence);
  elements.sourceTraceStatus.textContent = document.status === "reviewed" ? "проверено пользователем" : "нужна ручная проверка";
}

function renderVisitPrep(analysis) {
  const observations = analysis.observations || [];
  const abnormal = observations.filter((item) => ["high", "low"].includes(item.abnormal_flag));
  const questions = [];

  for (const item of abnormal.slice(0, 3)) {
    questions.push(`Что может объяснять, что ${item.name} ${item.abnormal_flag === "high" ? "выше" : "ниже"} референса?`);
  }
  if (!analysis.document_date) {
    questions.push("Какая дата документа считается медицински правильной для timeline?");
  }
  if (observations.length === 0) {
    questions.push("Какие ключевые выводы из этого документа стоит добавить в историю здоровья?");
  }
  questions.push("Нужно ли повторить анализ или обследование, и в какой срок?");

  elements.visitPrepBox.innerHTML = `
    <div>
      <span class="field-label">Подготовка к врачу</span>
      <strong>Вопросы по этому документу</strong>
    </div>
    <ul>
      ${questions.slice(0, 4).map((question) => `<li>${escapeHtml(question)}</li>`).join("")}
    </ul>
  `;
}

function renderWarnings(warnings, documentStatus = "") {
  if (!warnings.length) {
    elements.warningsBox.hidden = true;
    elements.warningsBox.textContent = "";
    elements.warningsBox.className = "warning-box";
    return;
  }
  const isReviewed = documentStatus === "reviewed";
  elements.warningsBox.hidden = false;
  elements.warningsBox.className = `warning-box ${isReviewed ? "reviewed" : "needs-check"}`;
  elements.warningsBox.innerHTML = `
    <div class="warning-heading">
      <strong>${isReviewed ? "Проверено вручную" : "Что это значит"}</strong>
      <span>${
        isReviewed
          ? "Ранее система видела техническое ограничение распознавания, но вы подтвердили данные вручную."
          : "Это не медицинская тревога. Это техническая подсказка: часть данных не удалось надежно распознать автоматически."
      }</span>
    </div>
    <ul>
      ${warnings.map((warning) => `<li>${escapeHtml(normalizeWarningText(warning))}</li>`).join("")}
    </ul>
    <p class="warning-footnote">${
      isReviewed
        ? "Документ больше не будет считаться требующим проверки."
        : "Если документ важен, сверьте карточку с оригиналом. После проверки нажмите “Подтвердить данные”."
    }</p>
  `;
}

function normalizeWarningText(warning) {
  const text = String(warning || "");
  if (text.includes("Tesseract OCR")) {
    return "Для фото или скана нужен OCR. В серверной версии будет выполнено распознавание текста и даты документа.";
  }
  if (text.includes("Дата документа не определена")) {
    return "Дата документа пока не определена автоматически. После OCR или ручной проверки документ попадет в правильную дату timeline.";
  }
  if (text.includes("Формат сохранен")) {
    return "Файл сохранен, но этот формат требует отдельной обработки или ручной проверки.";
  }
  return text;
}

function renderVerificationFlow(document, analysis) {
  if (!elements.verificationFlow) {
    return;
  }
  const items = buildVerificationItems(document, analysis);
  const doneCount = items.filter((item) => item.state === "done").length;
  const needsActionCount = items.filter((item) => item.state === "action").length;
  const stateLabel =
    document.status === "reviewed"
      ? "готово"
      : needsActionCount > 0
        ? `${needsActionCount} ${pluralize(needsActionCount, "пункт требует", "пункта требуют", "пунктов требуют")} внимания`
        : "можно подтвердить";

  elements.verificationFlow.innerHTML = `
    <div class="verification-heading">
      <div>
        <span class="field-label">Проверка перед сохранением в историю</span>
        <strong>${escapeHtml(stateLabel)}</strong>
      </div>
      <small>${doneCount} из ${items.length} пунктов выглядят готовыми</small>
    </div>
    <div class="verification-items">
      ${items.map(renderVerificationItem).join("")}
    </div>
  `;
  elements.verificationFlow.querySelectorAll("[data-verification-action]").forEach((button) => {
    button.addEventListener("click", () => handleVerificationAction(button.dataset.verificationAction));
  });
}

function buildVerificationItems(document, analysis) {
  const warnings = analysis.warnings || [];
  const observations = analysis.observations || [];
  const documentType = analysis.document_type || "unknown";
  const confidence = typeof analysis.classification_confidence === "number" ? analysis.classification_confidence : 0;
  const hasText = Boolean((analysis.text_preview || "").trim());
  const method = analysis.extraction_method || "unknown";
  const hasOcrWarning = warnings.some((warning) => /OCR|Tesseract|poppler|текст не извлечен/i.test(String(warning)));
  const isProcessing = ["uploaded", "text_extracted"].includes(document.status);

  return [
    {
      title: "Тип и папка",
      state: documentType !== "unknown" && confidence >= 0.65 ? "done" : "action",
      text:
        documentType !== "unknown"
          ? `${analysis.document_type_label || "Тип определен"} · папка ${getDocumentFolder(document).label}`
          : "Система не уверена, что это за документ. Укажите тип вручную.",
      action: "type",
      actionLabel: documentType === "unknown" ? "Указать тип" : "Исправить",
    },
    {
      title: "Дата документа",
      state: analysis.document_date ? "done" : "action",
      text: analysis.document_date
        ? `Дата для timeline: ${formatDocumentDateLabel(analysis)}`
        : "Дата не определена. Для истории здоровья ее лучше указать вручную.",
      action: "date",
      actionLabel: analysis.document_date ? "Исправить" : "Указать дату",
    },
    {
      title: "Текст и OCR",
      state: isProcessing ? "pending" : hasOcrWarning || !hasText ? "action" : "done",
      text: isProcessing
        ? "Файл еще обрабатывается."
        : hasOcrWarning
          ? "Часть текста не распознана надежно. Запустите повторное OCR-распознавание после установки OCR-модуля."
          : hasText
            ? `Текст извлечен: ${formatExtractionMethod(method)}.`
            : "Текст не извлечен. Для скана или фото нужен OCR/ручная проверка.",
      action: hasOcrWarning || !hasText ? "reprocess" : "preview",
      actionLabel: hasOcrWarning || !hasText ? "Распознать заново" : "Открыть оригинал",
    },
    {
      title: "Показатели",
      state: documentType === "lab_result" ? (observations.length > 0 ? "done" : "action") : "neutral",
      text:
        documentType === "lab_result"
          ? observations.length > 0
            ? `${observations.length} ${pluralize(observations.length, "показатель найден", "показателя найдены", "показателей найдено")}. Проверьте значения и референсы.`
            : "Это анализ, но показатели не найдены. Нужен OCR или ручной разбор."
          : "Для этого типа документа лабораторные показатели могут не применяться.",
      action: documentType === "lab_result" && observations.length === 0 ? "reprocess" : null,
      actionLabel: "Распознать заново",
    },
    {
      title: "Подтверждение",
      state: document.status === "reviewed" ? "done" : "action",
      text:
        document.status === "reviewed"
          ? "Вы подтвердили документ. Ассистент может использовать его как более надежный источник."
          : "После сверки типа, даты и важных данных подтвердите документ.",
      action: document.status === "reviewed" ? null : "confirm",
      actionLabel: "Подтвердить",
    },
  ];
}

function renderVerificationItem(item) {
  const actionButton = item.action
    ? `<button class="text-button" type="button" data-verification-action="${escapeHtml(item.action)}">${escapeHtml(item.actionLabel)}</button>`
    : "";
  return `
    <div class="verification-item ${escapeHtml(item.state)}">
      <span class="verification-status" aria-hidden="true"></span>
      <div>
        <strong>${escapeHtml(item.title)}</strong>
        <p>${escapeHtml(item.text)}</p>
      </div>
      ${actionButton}
    </div>
  `;
}

function handleVerificationAction(action) {
  if (action === "type") {
    handleEditDocumentType();
    return;
  }
  if (action === "date") {
    handleEditDocumentDate();
    return;
  }
  if (action === "preview") {
    openDocumentPreview(state.selectedId);
    return;
  }
  if (action === "reprocess") {
    handleReprocessDocument();
    return;
  }
  if (action === "confirm") {
    handleReviewDocument();
  }
}

async function handleReprocessDocument() {
  if (!state.selectedId) {
    setStatus("Выберите документ для повторного распознавания.");
    return;
  }
  setStatus("Запускаю повторное распознавание документа...");
  try {
    const updated = await fetchJson(`/api/documents/${encodeURIComponent(state.selectedId)}/reprocess`, {
      method: "POST",
    });
    replaceDocument(updated);
    state.expandedFolders.add(getDocumentFolder(updated).key);
    renderDocumentDetail(updated);
    renderDocumentsList();
    await loadSnapshot();
    renderTodayPanel();
    const analysis = updated.analysis || {};
    const observations = analysis.observations || [];
    const textReady = Boolean((analysis.text_preview || "").trim());
    if (textReady) {
      setStatus(
        observations.length > 0
          ? `OCR/разбор выполнен: найдено показателей ${observations.length}. Теперь можно объяснить документ.`
          : "OCR/разбор выполнен: текст извлечен. Теперь можно объяснить документ простым языком.",
      );
    } else {
      setStatus("Повторное распознавание выполнено, но текст не извлечен. Проверьте OCR-зависимости и качество файла.");
    }
  } catch (error) {
    setStatus(error.message);
  }
}

function formatExtractionMethod(method) {
  const labels = {
    pdf_text: "текстовый слой PDF",
    pdf_text_layer: "текстовый слой PDF",
    pdf_page_ocr: "OCR страницы PDF",
    image_ocr: "OCR изображения",
    docx_text: "текст DOCX",
    plain_text: "текстовый файл",
    zip_manifest: "структура архива",
  };
  return labels[method] || method || "способ не указан";
}

function renderObservations(observations) {
  if (!observations.length) {
    if (elements.observationsWrap) {
      elements.observationsWrap.hidden = true;
    }
    elements.observationsTable.innerHTML = `
      <tr>
        <td colspan="5">В этом документе отдельные числовые показатели не выделены.</td>
      </tr>
    `;
    return;
  }

  if (elements.observationsWrap) {
    elements.observationsWrap.hidden = false;
  }
  elements.observationsTable.innerHTML = observations
    .map((item) => {
      const value = `${escapeHtml(item.value)}${item.unit ? ` ${escapeHtml(item.unit)}` : ""}`;
      return `
        <tr title="${escapeHtml(item.source_fragment || "")}">
          <td>${escapeHtml(item.name)}</td>
          <td>${value}</td>
          <td>${escapeHtml(item.reference_range || "нет данных")}</td>
          <td>${renderFlag(item.abnormal_flag)}</td>
          <td>
            <div class="row-actions">
              <span class="review-chip ${item.reviewed_by_user ? "reviewed" : ""}" title="${
                item.reviewed_by_user
                  ? "Пользователь вручную сверил этот показатель с оригиналом."
                  : "Показатель извлечен автоматически и еще не сверен с оригиналом."
              }">${item.reviewed_by_user ? "сверено" : "не сверено"}</span>
              <button class="text-button" type="button" data-observation-discuss-id="${escapeHtml(item.id)}">Обсудить</button>
              <button class="text-button" type="button" data-observation-id="${escapeHtml(item.id)}">Исправить</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");

  elements.observationsTable.querySelectorAll("[data-observation-id]").forEach((button) => {
    button.addEventListener("click", () => handleEditObservation(button.dataset.observationId));
  });
  elements.observationsTable.querySelectorAll("[data-observation-discuss-id]").forEach((button) => {
    button.addEventListener("click", () => startObservationDiscussion(button.dataset.observationDiscussId));
  });
}

function renderFlag(flag) {
  const labels = {
    normal: "в пределах нормы",
    high: "выше нормы",
    low: "ниже нормы",
    unknown: "нужно проверить",
  };
  const titles = {
    normal: "Значение попадает в референс лаборатории.",
    high: "Значение выше референса лаборатории. Это не диагноз, а повод обсудить показатель в контексте.",
    low: "Значение ниже референса лаборатории. Это не диагноз, а повод обсудить показатель в контексте.",
    unknown: "Система не смогла надежно оценить показатель: нет референса, единиц или требуется ручная проверка.",
  };
  const safeFlag = labels[flag] ? flag : "unknown";
  return `<span class="status-pill status-${safeFlag}" title="${escapeHtml(titles[safeFlag])}">${labels[safeFlag]}</span>`;
}

function groupDocumentsByFolder(documents) {
  const grouped = new Map();
  for (const doc of documents) {
    const folder = getDocumentFolder(doc);
    if (!grouped.has(folder.key)) {
      grouped.set(folder.key, []);
    }
    grouped.get(folder.key).push(doc);
  }
  return grouped;
}

function sortDocumentsByMedicalDate(documents) {
  return [...documents].sort((left, right) => {
    const leftDate = left.analysis?.document_date || left.created_at || "";
    const rightDate = right.analysis?.document_date || right.created_at || "";
    return rightDate.localeCompare(leftDate);
  });
}

function getDocumentFolder(doc) {
  const analysis = doc.analysis || {};
  if (analysis.folder_key && analysis.folder_label) {
    return { key: analysis.folder_key, label: analysis.folder_label };
  }
  return DOCUMENT_TYPE_TO_FOLDER[analysis.document_type] || DOCUMENT_TYPE_TO_FOLDER.unknown;
}

async function handleReviewDocument() {
  if (!state.selectedId) {
    return;
  }
  const originalText = elements.reviewButton.textContent;
  elements.reviewButton.disabled = true;
  elements.reviewButton.textContent = "Подтверждаю...";
  setStatus("Сохраняю подтверждение документа...");
  try {
    const document = await fetchJson(`/api/documents/${encodeURIComponent(state.selectedId)}/review`, {
      method: "PATCH",
    });
    replaceDocument(document);
    renderDocumentDetail(document);
    renderDocumentsList();
    await loadSnapshot();
    renderTodayPanel();
    setStatus("Данные подтверждены. Документ больше не считается требующим проверки.");
  } catch (error) {
    setStatus(error.message);
    elements.reviewButton.textContent = originalText;
  } finally {
    const selected = state.documents.find((item) => item.id === state.selectedId);
    elements.reviewButton.disabled = selected?.status === "reviewed";
    elements.reviewButton.textContent = selected?.status === "reviewed" ? "Данные подтверждены" : "Подтвердить данные";
  }
}

function handleEditDocumentType() {
  const document = state.documents.find((item) => item.id === state.selectedId);
  if (!document) {
    return;
  }
  if (!elements.documentTypeEditor) {
    return;
  }

  closeDocumentDateEditor();
  const currentType = document.analysis?.document_type || "unknown";
  elements.documentTypeEditor.hidden = false;
  elements.documentTypeEditor.innerHTML = `
    <form class="inline-edit-form" data-document-type-form>
      <label>
        <span class="field-label">Новый тип документа</span>
        <select data-document-type-select>
          ${DOCUMENT_TYPE_OPTIONS.map(
            (option) => `
              <option value="${escapeHtml(option.value)}" ${option.value === currentType ? "selected" : ""}>
                ${escapeHtml(option.label)}
              </option>
            `,
          ).join("")}
        </select>
      </label>
      <p class="inline-edit-help">После сохранения документ автоматически перейдет в соответствующую папку.</p>
      <div class="inline-edit-actions">
        <button class="primary-button" type="submit">Сохранить</button>
        <button class="secondary-button" type="button" data-inline-edit-cancel>Отмена</button>
      </div>
    </form>
  `;

  const form = elements.documentTypeEditor.querySelector("[data-document-type-form]");
  const select = elements.documentTypeEditor.querySelector("[data-document-type-select]");
  elements.documentTypeEditor.querySelector("[data-inline-edit-cancel]")?.addEventListener("click", closeDocumentTypeEditor);
  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const option = DOCUMENT_TYPE_OPTIONS.find((item) => item.value === select?.value);
    await saveDocumentType(document, option, form);
  });
  select?.focus();
}

async function saveDocumentType(document, option, form) {
  if (!option) {
    setStatus("Тип документа не изменен: выберите значение из списка.");
    return;
  }

  elements.editDocumentTypeButton.disabled = true;
  setFormSubmitting(form, true);
  setStatus("Сохраняю тип документа и папку...");
  try {
    const updated = await fetchJson(`/api/documents/${encodeURIComponent(document.id)}/classification`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_type: option.value }),
    });
    replaceDocument(updated);
    state.expandedFolders.add(getDocumentFolder(updated).key);
    renderDocumentDetail(updated);
    renderDocumentsList();
    await loadSnapshot();
    renderTodayPanel();
    setStatus(`Тип документа исправлен: ${option.label}. Проверьте данные и подтвердите документ.`);
  } catch (error) {
    setStatus(error.message);
  } finally {
    elements.editDocumentTypeButton.disabled = false;
    setFormSubmitting(form, false);
  }
}

function handleEditDocumentDate() {
  const document = state.documents.find((item) => item.id === state.selectedId);
  if (!document) {
    return;
  }
  if (!elements.documentDateEditor) {
    return;
  }

  closeDocumentTypeEditor();
  const currentDate = document.analysis?.document_date || "";
  elements.documentDateEditor.hidden = false;
  elements.documentDateEditor.innerHTML = `
    <form class="inline-edit-form" data-document-date-form>
      <label>
        <span class="field-label">Дата для истории здоровья</span>
        <input data-document-date-input type="date" value="${escapeHtml(currentDate)}" />
      </label>
      <p class="inline-edit-help">Указывайте дату исследования или заключения из самого документа, а не дату загрузки файла.</p>
      <div class="inline-edit-actions">
        <button class="primary-button" type="submit">Сохранить</button>
        <button class="secondary-button" type="button" data-inline-edit-unknown>Дата неизвестна</button>
        <button class="secondary-button" type="button" data-inline-edit-cancel>Отмена</button>
      </div>
    </form>
  `;

  const form = elements.documentDateEditor.querySelector("[data-document-date-form]");
  const input = elements.documentDateEditor.querySelector("[data-document-date-input]");
  elements.documentDateEditor.querySelector("[data-inline-edit-cancel]")?.addEventListener("click", closeDocumentDateEditor);
  elements.documentDateEditor.querySelector("[data-inline-edit-unknown]")?.addEventListener("click", async () => {
    await saveDocumentDate(document, "", form);
  });
  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    await saveDocumentDate(document, input?.value.trim() || "", form);
  });
  input?.focus();
}

async function saveDocumentDate(document, value, form) {
  const trimmed = value.trim();
  if (trimmed && !/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    setStatus("Дата должна быть в формате ГГГГ-ММ-ДД, например 2026-04-25.");
    return;
  }

  elements.editDocumentDateButton.disabled = true;
  setFormSubmitting(form, true);
  setStatus(trimmed ? "Сохраняю дату документа..." : "Убираю дату документа...");
  try {
    const updated = await fetchJson(`/api/documents/${encodeURIComponent(document.id)}/date`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        document_date: trimmed || null,
        document_date_precision: trimmed ? "day" : "unknown",
      }),
    });
    replaceDocument(updated);
    renderDocumentDetail(updated);
    renderDocumentsList();
    await loadSnapshot();
    renderTodayPanel();
    setStatus(trimmed ? "Дата документа сохранена." : "Дата документа очищена.");
  } catch (error) {
    setStatus(error.message);
  } finally {
    elements.editDocumentDateButton.disabled = false;
    setFormSubmitting(form, false);
  }
}

function hideInlineDocumentEditors() {
  closeDocumentTypeEditor();
  closeDocumentDateEditor();
}

function closeDocumentTypeEditor() {
  if (!elements.documentTypeEditor) {
    return;
  }
  elements.documentTypeEditor.hidden = true;
  elements.documentTypeEditor.innerHTML = "";
}

function closeDocumentDateEditor() {
  if (!elements.documentDateEditor) {
    return;
  }
  elements.documentDateEditor.hidden = true;
  elements.documentDateEditor.innerHTML = "";
}

async function handleEditObservation(observationId) {
  const document = state.documents.find((item) => item.id === state.selectedId);
  const observation = document?.analysis?.observations?.find((item) => item.id === observationId);
  if (!document || !observation) {
    return;
  }

  const value = window.prompt("Новое значение показателя", observation.value);
  if (value === null) {
    return;
  }
  const unit = window.prompt("Единица измерения", observation.unit || "");
  if (unit === null) {
    return;
  }
  const referenceRange = window.prompt("Референс, например 4.0-9.0", observation.reference_range || "");
  if (referenceRange === null) {
    return;
  }

  const updated = await fetchJson(
    `/api/documents/${encodeURIComponent(document.id)}/observations/${encodeURIComponent(observationId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        value: value.trim(),
        unit: unit.trim() || null,
        reference_range: referenceRange.trim() || null,
      }),
    }
  );
  replaceDocument(updated);
  renderDocumentDetail(updated);
  renderDocumentsList();
  await loadSnapshot();
  renderTodayPanel();
}

async function startObservationDiscussion(observationId) {
  const document = state.documents.find((item) => item.id === state.selectedId);
  const observation = document?.analysis?.observations?.find((item) => item.id === observationId);
  if (!document || !observation) {
    setStatus("Не удалось найти показатель для обсуждения.");
    return;
  }
  const value = `${observation.value}${observation.unit ? ` ${observation.unit}` : ""}`;
  const reference = observation.reference_range || "референс не указан";
  const question = `Что значит показатель ${observation.name}: ${value}, референс ${reference}, и что спросить у врача?`;
  elements.assistantQuestionInput.value = question;
  await createAssistantReport(question, observationId);
}

async function loadTreatmentPlan() {
  if (!elements.treatmentList) {
    return;
  }
  try {
    const parsed = await fetchJson("/api/treatment/plan");
    state.treatmentPlan = {
      medications: Array.isArray(parsed.medications) ? parsed.medications : [],
      note: typeof parsed.note === "string" ? parsed.note : "",
    };
    renderTreatmentPlan();
  } catch (error) {
    state.treatmentPlan = { medications: [], note: "" };
    renderTreatmentPlan();
    setStatus(`Расписание приема медикаментов временно недоступно: ${error.message}`);
  }
}

async function handleTreatmentAdd(event) {
  event.preventDefault();
  const name = elements.treatmentName.value.trim();
  const time = elements.treatmentTime.value;
  if (!name || !time) {
    setStatus("Укажите название и время приема.");
    return;
  }
  const stockValue = elements.treatmentStock.value;
  const stock = stockValue === "" ? null : Math.max(0, Number.parseInt(stockValue, 10) || 0);
  const reminderEnabled = Boolean(elements.treatmentReminder?.checked);
  if (reminderEnabled) {
    await requestTreatmentNotificationPermission();
  }

  const submitButton = elements.treatmentForm.querySelector("button[type='submit']");
  submitButton.disabled = true;
  setStatus("Сохраняю прием в расписание...");
  try {
    await fetchJson("/api/treatment/items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        dose: elements.treatmentDose.value.trim(),
        doctor_note: elements.treatmentDoctorNote.value.trim(),
        time,
        stock,
        reminder_enabled: reminderEnabled,
      }),
    });
    elements.treatmentForm.reset();
    await loadTreatmentPlan();
    setStatus("Прием добавлен в расписание. Это учет, а не медицинское назначение.");
  } catch (error) {
    setStatus(error.message);
  } finally {
    submitButton.disabled = false;
  }
}

async function handleTreatmentNoteSave(event) {
  event.preventDefault();
  const button = elements.treatmentNoteForm.querySelector("button[type='submit']");
  button.disabled = true;
  setStatus("Сохраняю заметку по самочувствию...");
  try {
    const payload = await fetchJson("/api/treatment/note", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ note: elements.treatmentNote.value.trim() }),
    });
    state.treatmentPlan.note = payload.note || "";
    renderTreatmentPlan();
    setStatus("Заметка по самочувствию сохранена в хранилище.");
  } catch (error) {
    setStatus(error.message);
  } finally {
    button.disabled = false;
  }
}

async function setTreatmentStatus(itemId, status) {
  setStatus("Обновляю статус приема...");
  try {
    await fetchJson(`/api/treatment/items/${encodeURIComponent(itemId)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    await loadTreatmentPlan();
    setStatus(status === "taken" ? "Прием отмечен как выполненный." : "Прием отмечен как пропущенный.");
  } catch (error) {
    setStatus(error.message);
  }
}

async function deleteTreatmentItem(itemId) {
  setStatus("Удаляю прием из расписания...");
  try {
    await fetchJson(`/api/treatment/items/${encodeURIComponent(itemId)}`, {
      method: "DELETE",
    });
    await loadTreatmentPlan();
    setStatus("Прием удален из расписания.");
  } catch (error) {
    setStatus(error.message);
  }
}

function renderTreatmentPlan() {
  if (!elements.treatmentList) {
    return;
  }
  const medications = [...state.treatmentPlan.medications].sort((left, right) =>
    String(left.time || "").localeCompare(String(right.time || ""))
  );
  const takenCount = medications.filter((item) => item.status === "taken").length;
  const lowStockCount = medications.filter((item) => typeof item.stock === "number" && item.stock <= 3).length;
  elements.treatmentTotalCount.textContent = medications.length;
  elements.treatmentTakenCount.textContent = takenCount;
  elements.treatmentLowStockCount.textContent = lowStockCount;
  elements.treatmentNote.value = state.treatmentPlan.note || "";

  if (medications.length === 0) {
    elements.treatmentList.innerHTML = `
      <div class="treatment-empty">
        <strong>Расписание пока пустое</strong>
        <span>Добавьте назначение врача или то, что уже принимаете, чтобы видеть приемы по времени.</span>
      </div>
    `;
    return;
  }

  elements.treatmentList.innerHTML = renderTreatmentSchedule(medications);
  elements.treatmentList.querySelectorAll("[data-treatment-status]").forEach((button) => {
    button.addEventListener("click", () => setTreatmentStatus(button.dataset.treatmentId, button.dataset.treatmentStatus));
  });
  elements.treatmentList.querySelectorAll("[data-treatment-delete]").forEach((button) => {
    button.addEventListener("click", () => deleteTreatmentItem(button.dataset.treatmentDelete));
  });
}

function renderTreatmentSchedule(medications) {
  const periods = [
    { key: "morning", label: "Утро", range: "06:00-11:59" },
    { key: "day", label: "День", range: "12:00-17:59" },
    { key: "evening", label: "Вечер", range: "18:00-22:59" },
    { key: "night", label: "Ночь", range: "23:00-05:59" },
  ];
  return periods
    .map((period) => {
      const items = medications.filter((item) => getTreatmentPeriod(item.time).key === period.key);
      if (items.length === 0) {
        return "";
      }
      return `
        <section class="treatment-period">
          <div class="treatment-period-heading">
            <strong>${escapeHtml(period.label)}</strong>
            <span>${escapeHtml(period.range)} · ${items.length} ${pluralize(items.length, "прием", "приема", "приемов")}</span>
          </div>
          ${items.map(renderTreatmentItem).join("")}
        </section>
      `;
    })
    .join("");
}

function renderTreatmentItem(item) {
  const hasLowStock = typeof item.stock === "number" && item.stock <= 3;
  const stockText = typeof item.stock === "number" ? `${item.stock} шт.` : "остаток не указан";
  const reminderText = item.reminder_enabled ? "напоминание включено" : "без напоминания";
  const doctorNote = item.doctor_note
    ? `<p class="treatment-doctor-note"><span>Комментарий врача:</span> ${escapeHtml(item.doctor_note)}</p>`
    : "";
  return `
    <article class="treatment-item ${hasLowStock ? "low-stock" : ""}">
      <div class="treatment-item-main">
        <time>${escapeHtml(item.time || "--:--")}</time>
        <div>
          <strong>${escapeHtml(item.name)}</strong>
          <span>${escapeHtml(item.dose || "дозировка не указана")}</span>
        </div>
      </div>
      <div class="treatment-item-meta">
        <span class="treatment-status ${escapeHtml(item.status || "planned")}">${escapeHtml(formatTreatmentStatus(item.status))}</span>
        <span class="${hasLowStock ? "stock-warning" : ""}">${escapeHtml(hasLowStock ? `Заканчивается: ${stockText}` : stockText)}</span>
        <span>${escapeHtml(reminderText)}</span>
      </div>
      ${doctorNote}
      <div class="treatment-actions">
        <button class="secondary-button" type="button" data-treatment-id="${escapeHtml(item.id)}" data-treatment-status="taken">Принял</button>
        <button class="secondary-button" type="button" data-treatment-id="${escapeHtml(item.id)}" data-treatment-status="skipped">Пропустил</button>
        <button class="text-button" type="button" data-treatment-delete="${escapeHtml(item.id)}">Удалить</button>
      </div>
    </article>
  `;
}

function formatTreatmentStatus(status) {
  const labels = {
    planned: "по плану",
    taken: "принято",
    skipped: "пропущено",
  };
  return labels[status] || labels.planned;
}

function getTreatmentPeriod(timeValue) {
  const hour = Number.parseInt(String(timeValue || "00:00").split(":", 1)[0], 10);
  if (hour >= 6 && hour < 12) {
    return { key: "morning" };
  }
  if (hour >= 12 && hour < 18) {
    return { key: "day" };
  }
  if (hour >= 18 && hour < 23) {
    return { key: "evening" };
  }
  return { key: "night" };
}

function startTreatmentReminderLoop() {
  if (state.treatmentReminderTimer || !window.setInterval) {
    return;
  }
  state.treatmentReminderTimer = window.setInterval(checkTreatmentReminders, 30000);
  window.setTimeout(checkTreatmentReminders, 1000);
}

async function requestTreatmentNotificationPermission() {
  if (!("Notification" in window)) {
    setStatus("Браузерные уведомления недоступны. План сохранится без системного напоминания.");
    return false;
  }
  if (Notification.permission === "granted") {
    return true;
  }
  if (Notification.permission === "denied") {
    setStatus("Уведомления запрещены в браузере. Разрешите их в настройках сайта, если нужны напоминания.");
    return false;
  }
  const permission = await Notification.requestPermission();
  return permission === "granted";
}

function checkTreatmentReminders() {
  if (!("Notification" in window) || Notification.permission !== "granted") {
    return;
  }
  const now = new Date();
  const currentTime = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
  const todayKey = now.toISOString().slice(0, 10);
  for (const item of state.treatmentPlan.medications) {
    if (!item.reminder_enabled || item.status !== "planned" || item.time !== currentTime) {
      continue;
    }
    const notificationKey = `${todayKey}:${item.id}:${item.time}`;
    if (state.treatmentNotifiedKeys.has(notificationKey)) {
      continue;
    }
    state.treatmentNotifiedKeys.add(notificationKey);
    const dose = item.dose ? `, ${item.dose}` : "";
    new Notification("AI Health Helper: план приема", {
      body: `${item.name}${dose}. Отметьте “Принял” после приема.`,
      tag: notificationKey,
    });
  }
}

function replaceDocument(document) {
  const index = state.documents.findIndex((item) => item.id === document.id);
  if (index >= 0) {
    state.documents[index] = document;
  } else {
    state.documents.unshift(document);
  }
}

function formatProcessingStatus(status) {
  const labels = {
    uploaded: "загружен",
    text_extracted: "текст извлечен",
    parsed: "разобран",
    needs_review: "нужна проверка",
    reviewed: "проверен",
  };
  return labels[status] || "в обработке";
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(error?.detail || error?.error || `HTTP ${response.status}`);
  }
  return response.json();
}

function setStatus(message) {
  elements.uploadStatus.textContent = message;
}

function setRefreshState(isLoading) {
  elements.refreshButton.disabled = isLoading;
  elements.refreshButton.classList.toggle("is-loading", isLoading);
  elements.refreshButton.setAttribute("aria-busy", isLoading ? "true" : "false");
  elements.refreshButton.textContent = isLoading ? "Обновляю..." : "Обновить";
}

function setFormSubmitting(form, isSubmitting) {
  const submitButton = form?.querySelector('button[type="submit"]');
  if (!submitButton) {
    return;
  }
  submitButton.disabled = isSubmitting;
  submitButton.setAttribute("aria-busy", isSubmitting ? "true" : "false");
}

function formatPercent(value) {
  if (typeof value !== "number") {
    return "нет данных";
  }
  return `${Math.round(value * 100)}%`;
}

function formatDate(value) {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function formatMedicalDate(analysis) {
  const value = analysis?.document_date;
  if (!value) {
    return "";
  }
  const precision = analysis.document_date_precision || "day";
  const [year, month, day] = value.split("-");
  if (precision === "year") {
    return year;
  }
  if (precision === "month") {
    return `${month}.${year}`;
  }
  return `${day}.${month}.${year}`;
}

function formatDocumentDateLabel(analysis, missingLabel = "не определена") {
  return formatMedicalDate(analysis) || missingLabel;
}

function pluralize(count, one, few, many) {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) {
    return one;
  }
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) {
    return few;
  }
  return many;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function delay(ms) {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms);
  });
}
