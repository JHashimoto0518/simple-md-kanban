const PROJECTS = "/api/projects";
const PROJECT = decodeURIComponent(location.pathname.split("/")[1]); // URL の /<リポジトリ名>/
const API = `${PROJECTS}/${encodeURIComponent(PROJECT)}/tasks`;
const INTERVAL = 3000;
const $ = (id) => document.getElementById(id);

let board = null;      // サーバーから受け取った一覧
let boardText = "";    // 変化の有無を比べるための元データ
let dragged = null;    // ドラッグ中のタスク
let opened = null;     // 詳細を開いているタスク
let openedBody = "";   // 詳細を開いているタスクの、編集前の本文

// --- 通信 ---

async function request(path, method = "GET", body) {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("サーバーに接続できません。server.py が起動しているか確認してください。");
  }
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.error), { status: response.status });
  return data;
}
const taskPath = (id) => `${API}/${encodeURIComponent(id)}`;
const update = (task, changes) =>
  request(taskPath(task.id), "PATCH", { version: task.version, changes });

function showMessage(text) {
  $("message").textContent = text;
  $("message").hidden = !text;
}

// --- リポジトリ ---

const projectPath = (name) => `/${encodeURIComponent(name)}/`;

// リポジトリが1つなら名前だけ、複数なら切り替え欄を表示する
function showProjects(names) {
  const select = $("projects");
  const several = names.length > 1 || (names.length === 1 && names[0] !== PROJECT);
  $("project").textContent = several ? "" : PROJECT;
  select.hidden = !several;
  if (names.join("/") === [...select.options].map((o) => o.value).filter(Boolean).join("/")) return;
  select.replaceChildren(...names.map((name) => new Option(name, name)));
  if (!names.includes(PROJECT)) select.prepend(new Option("リポジトリを選択", ""));
  select.value = names.includes(PROJECT) ? PROJECT : "";
}

$("projects").onchange = (e) => {
  const name = e.target.value;
  e.target.value = PROJECT; // 「戻る」で戻ったときに、表示中のリポジトリと食い違わないようにする
  if (name) location.href = projectPath(name);
};

// 表示するリポジトリがないときの処理
async function chooseProject() {
  const { projects } = await request(PROJECTS);
  if (!PROJECT && projects.length) return location.replace(projectPath(projects[0]));
  showProjects(projects);
  throw new Error(PROJECT
    ? `リポジトリ「${PROJECT}」が見つかりません。`
    : "表示できるリポジトリがありません。リポジトリに .kanban フォルダーを作ると表示されます。");
}

// --- 一覧 ---

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function today() {
  const d = new Date();
  return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function compare(a, b) {
  const order = Object.keys(board.priorities);
  return order.indexOf(a.priority) - order.indexOf(b.priority)
    || (a.due || "9999").localeCompare(b.due || "9999")
    || a.id.localeCompare(b.id);
}

function card(task) {
  const node = element("button", "card");
  node.dataset.id = task.id;
  node.draggable = true;
  node.append(element("strong", "", task.title));
  const info = element("small");
  if (task.problems.length) {
    info.append(element("span", "problem", task.problems.join(" / ")));
  } else {
    info.append(element("span", task.priority, `優先度 ${board.priorities[task.priority]}`));
    if (task.status === "done") {
      if (task.completed) info.append(element("span", "", `完了 ${task.completed}`));
    } else if (task.due) {
      const late = task.due < today();
      info.append(element("span", late ? "late" : "", `${late ? "期限切れ" : "期限"} ${task.due}`));
    }
  }
  node.append(info);
  node.onclick = () => openDetail(task.id);
  node.ondragstart = (e) => {
    dragged = task;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", task.id);
    node.classList.add("dragging");
  };
  node.ondragend = () => {
    dragged = null;
    render();
  };
  return node;
}

function column(status, label, tasks) {
  const node = element("section", status ? "column" : "column fix");
  const heading = element("h2", "", label);
  heading.append(element("span", "", tasks.length));
  const cards = element("div", "cards");
  cards.append(...tasks.map(card));
  node.append(heading, cards);
  if (status) {
    node.ondragover = (e) => {
      if (!dragged) return;
      e.preventDefault();
      node.classList.add("over");
    };
    node.ondragleave = (e) => {
      if (!node.contains(e.relatedTarget)) node.classList.remove("over");
    };
    node.ondrop = (e) => {
      e.preventDefault();
      node.classList.remove("over");
      if (dragged && dragged.status !== status) move(dragged, status);
    };
  }
  return node;
}

function render() {
  if (!board || dragged) return;
  const focused = document.activeElement?.dataset?.id;
  const scroll = [...document.querySelectorAll(".cards")].map((n) => n.scrollTop);
  // タブは幅が狭いと後ろが省略されるため、ヘッダーとは逆にリポジトリ名を先にする
  document.title = `${PROJECT} - Simple MD Kanban`;
  $("new").disabled = false;

  const healthy = board.tasks.filter((t) => !t.problems.length);
  const broken = board.tasks.filter((t) => t.problems.length);
  const columns = Object.entries(board.statuses).map(([status, label]) => {
    const tasks = healthy.filter((t) => t.status === status).sort(compare);
    if (status === "done") { // 完了は新しい順
      tasks.sort((a, b) => b.completed.localeCompare(a.completed) || b.id.localeCompare(a.id));
    }
    return column(status, label, tasks);
  });
  if (broken.length) columns.push(column(null, "要修正", broken));
  $("board").replaceChildren(...columns);

  document.querySelectorAll(".cards").forEach((n, i) => { n.scrollTop = scroll[i] ?? 0; });
  if (focused) document.querySelector(`.card[data-id="${CSS.escape(focused)}"]`)?.focus();
}

async function refresh() {
  if (!PROJECT) return chooseProject();
  let next;
  try {
    next = await request(API);
  } catch (e) {
    if (e.status !== 404) throw e;
    return chooseProject();
  }
  showProjects(next.projects);
  const text = JSON.stringify(next);
  if (text === boardText) return;
  board = next;
  boardText = text;
  render();
  await syncDetail();
}

async function move(task, status) {
  try {
    await update(task, { status });
    showMessage("");
  } catch (e) {
    showMessage(e.status === 409
      ? `「${task.title}」はほかで更新されていたため、移動しませんでした。最新の内容を表示しています。`
      : `「${task.title}」を移動できませんでした。${e.message}`);
  }
  await refresh().catch(() => {});
}

// --- 作成 ---

function fillOptions(form) {
  for (const [name, options] of [["status", board.statuses], ["priority", board.priorities]]) {
    form.elements[name]?.replaceChildren(
      ...Object.entries(options).map(([value, label]) => new Option(label, value)));
  }
}
const formText = (form) => JSON.stringify([...new FormData(form)]);
let createInitial = ""; // 作成画面を開いたときの入力内容
const setError = (form, text) => { form.querySelector(".error").textContent = text; };

$("new").onclick = () => {
  const form = $("create-form");
  form.reset();
  fillOptions(form);
  form.elements.priority.value = "medium";
  setError(form, "");
  createInitial = formText(form);
  $("create").showModal();
};

$("create-form").onsubmit = async (e) => {
  e.preventDefault();
  const form = e.target;
  const button = form.querySelector(".primary");
  button.disabled = true;
  try {
    await request(API, "POST", Object.fromEntries(new FormData(form)));
    $("create").close();
    await refresh();
  } catch (error) {
    setError(form, error.message);
  } finally {
    button.disabled = false;
  }
};

// --- 詳細 ---

DOMPurify.addHook("afterSanitizeAttributes", (node) => {
  if (node.tagName === "A") {
    node.target = "_blank";
    node.rel = "noopener noreferrer";
  }
});

function showDetail(task) {
  opened = task;
  const form = $("detail-form");
  fillOptions(form);
  $("detail-title").textContent = task.title;
  $("detail-id").textContent = task.completed ? `${task.id}（完了 ${task.completed}）` : task.id;
  for (const name of ["status", "priority", "due"]) form.elements[name].value = task[name];
  const source = $("detail-source");
  source.value = task.body.replace(/^[\r\n]+/, "");
  openedBody = source.value; // 入力欄が改行コードをそろえるため、入れた後の値と比べる
  showBody(!source.hidden);
  $("save").disabled = true;
}

// 本文の入力欄と、入力内容のプレビューを切り替える
function showBody(editing) {
  const source = $("detail-source");
  const view = $("detail-body");
  source.hidden = !editing;
  view.hidden = editing;
  $("edit-body").textContent = editing ? "プレビュー" : "本文を編集";
  if (!editing) {
    view.innerHTML = DOMPurify.sanitize(marked.parse(source.value), { FORBID_TAGS: ["style", "form"] });
  }
}

$("edit-body").onclick = () => {
  const editing = $("detail-source").hidden;
  showBody(editing);
  if (editing) $("detail-source").focus();
};

function detailChanges() {
  const elements = $("detail-form").elements;
  const changes = Object.fromEntries(["status", "priority", "due"]
    .filter((name) => elements[name].value !== opened[name])
    .map((name) => [name, elements[name].value]));
  const body = $("detail-source").value;
  if (body !== openedBody) changes.body = body;
  return changes;
}
const hasDetailChanges = () => Object.keys(detailChanges()).length > 0;

async function openDetail(id) {
  try {
    const task = await request(taskPath(id));
    $("detail-source").hidden = true;
    showDetail(task);
    setError($("detail-form"), "");
    $("detail").showModal();
  } catch (e) {
    showMessage(`タスクを開けませんでした。${e.message}`);
  }
}

// 開いている間に更新されたら表示し直す。入力途中なら、保存時の競合検知に任せる。
async function syncDetail() {
  if (!$("detail").open || hasDetailChanges()) return;
  const latest = board.tasks.find((t) => t.id === opened.id);
  if (!latest) $("detail").close();
  else if (latest.version !== opened.version) showDetail(await request(taskPath(opened.id)));
}

$("detail").oninput = () => {
  $("save").disabled = !hasDetailChanges();
};

$("detail-form").onsubmit = async (e) => {
  e.preventDefault();
  const form = e.target;
  const changes = detailChanges();
  $("save").disabled = true;
  try {
    const task = await update(opened, changes);
    $("detail-source").hidden = true;
    showDetail(task);
    setError(form, "");
    await refresh();
  } catch (error) {
    if (error.status === 409 && "body" in changes) {
      // 書いた本文を失わないよう、入力を残す
      setError(form, "ほかで更新されていたため、保存していません。入力した内容は残しています。必要な部分をコピーし、タスクを開き直して最新の内容に反映してください。");
      $("save").disabled = false;
    } else if (error.status === 409) {
      try {
        showDetail(await request(taskPath(opened.id)));
        setError(form, "ほかで更新されていたため、保存しませんでした。最新の内容を確認して、もう一度変更してください。");
      } catch (e2) {
        setError(form, e2.message);
      }
    } else {
      setError(form, `保存できませんでした。${error.message}`);
      $("save").disabled = false;
    }
  }
};

document.querySelectorAll("[data-close]").forEach((button) => {
  button.onclick = () => closeDialog(button.closest("dialog"));
});

// --- ダイアログを閉じる ---

const hasUnsaved = {
  create: () => formText($("create-form")) !== createInitial,
  detail: hasDetailChanges,
};

// ボタン、Esc、外側のクリックのどれで閉じるときも、未保存の内容があれば確認する
function closeDialog(dialog) {
  if (hasUnsaved[dialog.id]() && !confirm("保存していない内容があります。破棄して閉じますか？")) return;
  dialog.close();
}

function isOutside(dialog, e) {
  if (e.target !== dialog) return false;
  const box = dialog.getBoundingClientRect(); // ダイアログ自身の余白は外側に含めない
  return e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom;
}

document.querySelectorAll("dialog").forEach((dialog) => {
  let pressedOutside = false; // 中で文字を選択し、外側でボタンを離したときは閉じない
  dialog.onpointerdown = (e) => { pressedOutside = isOutside(dialog, e); };
  dialog.onclick = (e) => {
    if (pressedOutside && isOutside(dialog, e)) closeDialog(dialog);
  };
  dialog.oncancel = (e) => { // Esc
    if (e.target !== dialog) return;
    e.preventDefault();
    closeDialog(dialog);
  };
});

// --- 自動更新 ---

let disconnected = false;
async function poll() {
  if (!document.hidden) {
    try {
      await refresh();
      if (disconnected) showMessage("");
      disconnected = false;
    } catch (e) {
      disconnected = true;
      showMessage(e.message);
    }
  }
  setTimeout(poll, INTERVAL);
}
poll();
