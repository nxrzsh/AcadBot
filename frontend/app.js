const API = "";

let token       = localStorage.getItem("acadbot_token") || "";
let studentName = localStorage.getItem("acadbot_name")  || "";
let studentUSN  = localStorage.getItem("acadbot_usn")   || "";

// ── Animated background ──────────────────────────────────────────────────────

(function initCanvas() {
  const canvas = document.getElementById("bg-canvas");
  const ctx    = canvas.getContext("2d");
  let W, H, points = [];

  function resize() {
    W = canvas.width  = window.innerWidth;
    H = canvas.height = window.innerHeight;
  }

  function makePoints(n) {
    points = [];
    for (let i = 0; i < n; i++) {
      points.push({
        x: Math.random() * W,
        y: Math.random() * H,
        vx: (Math.random() - 0.5) * 0.4,
        vy: (Math.random() - 0.5) * 0.4,
        r: Math.random() * 1.5 + 0.5,
      });
    }
  }

  function draw() {
    ctx.clearRect(0, 0, W, H);

    // Draw grid
    ctx.strokeStyle = "rgba(0, 212, 255, 0.04)";
    ctx.lineWidth = 1;
    const gridSize = 60;
    for (let x = 0; x < W; x += gridSize) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
    }
    for (let y = 0; y < H; y += gridSize) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
    }

    // Move and draw points
    points.forEach(p => {
      p.x += p.vx; p.y += p.vy;
      if (p.x < 0 || p.x > W) p.vx *= -1;
      if (p.y < 0 || p.y > H) p.vy *= -1;

      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(0, 212, 255, 0.6)";
      ctx.fill();
    });

    // Draw connections
    for (let i = 0; i < points.length; i++) {
      for (let j = i + 1; j < points.length; j++) {
        const dx = points[i].x - points[j].x;
        const dy = points[i].y - points[j].y;
        const dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < 120) {
          ctx.beginPath();
          ctx.moveTo(points[i].x, points[i].y);
          ctx.lineTo(points[j].x, points[j].y);
          ctx.strokeStyle = `rgba(0, 212, 255, ${0.12 * (1 - dist / 120)})`;
          ctx.lineWidth = 0.5;
          ctx.stroke();
        }
      }
    }

    requestAnimationFrame(draw);
  }

  resize();
  makePoints(60);
  draw();
  window.addEventListener("resize", () => { resize(); makePoints(60); });
})();

// ── On load ──────────────────────────────────────────────────────────────────

window.onload = () => {
  if (token) {
    showChat();
    loadHistory();
  }
};

// ── Login ─────────────────────────────────────────────────────────────────────

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const usn  = document.getElementById("usn-input").value.trim();
  const pass = document.getElementById("pass-input").value;
  const err  = document.getElementById("login-error");
  const btn  = e.target.querySelector("button");

  err.textContent = "";
  btn.querySelector(".btn-text").textContent = "CONNECTING...";
  btn.disabled = true;

  try {
    const res  = await fetch(`${API}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usn, password: pass })
    });
    const data = await res.json();

    if (!res.ok) {
      err.textContent = `⚠ ${data.detail || "Authentication failed"}`;
      btn.querySelector(".btn-text").textContent = "INITIALIZE SESSION";
      btn.disabled = false;
      return;
    }

    token       = data.access_token;
    studentName = data.name;
    studentUSN  = data.usn;

    localStorage.setItem("acadbot_token", token);
    localStorage.setItem("acadbot_name",  studentName);
    localStorage.setItem("acadbot_usn",   studentUSN);

    showChat();
    addMessage("bot", `System initialized. Welcome, ${studentName.split(" ")[0]}. How can I assist you today?`);
  } catch {
    err.textContent = "⚠ Could not connect to server.";
    btn.querySelector(".btn-text").textContent = "INITIALIZE SESSION";
    btn.disabled = false;
  }
});

// ── Show chat ─────────────────────────────────────────────────────────────────

function showChat() {
  document.getElementById("login-screen").classList.add("hidden");
  document.getElementById("chat-screen").classList.remove("hidden");
  document.getElementById("student-name").textContent  = studentName;
  document.getElementById("student-usn").textContent   = studentUSN;
  document.getElementById("profile-avatar").textContent = studentName.charAt(0).toUpperCase();
}

// ── Load history ──────────────────────────────────────────────────────────────

async function loadHistory() {
  try {
    const res  = await fetch(`${API}/chat/history`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    const data = await res.json();
    const msgs = data.messages || [];
    if (msgs.length === 0) {
      addMessage("bot", `System initialized. Welcome back, ${studentName.split(" ")[0]}. How can I assist you today?`);
    } else {
      msgs.forEach(m => addMessage(m.role === "user" ? "user" : "bot", m.content));
    }
  } catch { /* server may be starting */ }
}

// ── Send message ──────────────────────────────────────────────────────────────

async function sendMessage() {
  const input = document.getElementById("msg-input");
  const text  = input.value.trim();
  if (!text) return;

  input.value = "";
  addMessage("user", text);

  const typingEl = addTyping();
  document.getElementById("send-btn").disabled = true;

  try {
    const res  = await fetch(`${API}/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`
      },
      body: JSON.stringify({ message: text })
    });

    typingEl.remove();

    if (res.status === 401) { logout(); return; }
    if (!res.ok) { addMessage("bot", "⚠ System error. Please try again."); return; }

    const data = await res.json();
    addMessage("bot", data.reply);
  } catch {
    typingEl.remove();
    addMessage("bot", "⚠ Connection lost. Check server status.");
  } finally {
    document.getElementById("send-btn").disabled = false;
    input.focus();
  }
}

function sendQuick(text) {
  document.getElementById("msg-input").value = text;
  sendMessage();
}

function handleKey(e) {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function addMessage(type, text) {
  const container = document.getElementById("messages");
  const row   = document.createElement("div");
  row.className = `msg-row ${type}`;

  const avatar = document.createElement("div");
  avatar.className = "msg-avatar";
  avatar.textContent = type === "user" ? studentName.charAt(0).toUpperCase() : "⬡";

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.textContent = text;

  row.appendChild(avatar);
  row.appendChild(bubble);
  container.appendChild(row);
  container.scrollTop = container.scrollHeight;
  return row;
}

function addTyping() {
  const container = document.getElementById("messages");
  const row   = document.createElement("div");
  row.className = "msg-row bot";

  const avatar = document.createElement("div");
  avatar.className = "msg-avatar";
  avatar.textContent = "⬡";

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.innerHTML = '<div class="typing-dots"><span></span><span></span><span></span></div>';

  row.appendChild(avatar);
  row.appendChild(bubble);
  container.appendChild(row);
  container.scrollTop = container.scrollHeight;
  return row;
}

async function clearChat() {
  await fetch(`${API}/chat/history`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` }
  });
  document.getElementById("messages").innerHTML = "";
  addMessage("bot", "Session memory cleared. Ready for new queries.");
}

function logout() {
  localStorage.clear();
  token = studentName = studentUSN = "";
  document.getElementById("login-screen").classList.remove("hidden");
  document.getElementById("chat-screen").classList.add("hidden");
  document.getElementById("messages").innerHTML = "";
  document.getElementById("usn-input").value  = "";
  document.getElementById("pass-input").value = "";
}
