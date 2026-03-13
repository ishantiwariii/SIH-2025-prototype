document.addEventListener("DOMContentLoaded", () => {
  const token = window.AUTH_TOKEN || localStorage.getItem("access_token");
  if (!token) return;

  const btn = document.getElementById("chatbot-btn");
  const windowChat = document.getElementById("chatbot-window");
  const messages = document.getElementById("chatbot-messages");
  const input = document.getElementById("chatbot-text");
  const sendBtn = document.getElementById("chatbot-send");

  // helper to save messages in localStorage
  function saveMessage(text, fromBot = true) {
    const chatHistory = JSON.parse(
      localStorage.getItem("chatMessages") || "[]"
    );
    chatHistory.push({ text, fromBot });
    localStorage.setItem("chatMessages", JSON.stringify(chatHistory));
  }

  // helper to render messages from storage
  function loadMessages() {
    messages.innerHTML = ""; // CLEAR old messages first
    const chatHistory = JSON.parse(
      localStorage.getItem("chatMessages") || "[]"
    );
    chatHistory.forEach((msg) => addMessage(msg.text, msg.fromBot, false));
  }

  // add message to chat window
  function addMessage(text, fromBot = true, save = true) {
    const div = document.createElement("div");
    div.textContent = text;
    div.style.margin = "5px 0";
    div.style.padding = "5px 10px";
    div.style.borderRadius = "5px";
    div.style.background = fromBot ? "#eee" : "#1abc9c";
    div.style.color = fromBot ? "#000" : "#fff";
    div.style.alignSelf = fromBot ? "flex-start" : "flex-end";
    messages.appendChild(div);
    messages.scrollTo({ top: messages.scrollHeight, behavior: "smooth" });

    if (save) saveMessage(text, fromBot);
  }

  // toggle chat window
  btn.addEventListener("click", () => {
    if (windowChat.style.display === "flex") {
      windowChat.style.display = "none";
      localStorage.setItem("chatClosed", "true");
    } else {
      windowChat.style.display = "flex";
      windowChat.style.flexDirection = "column";
      localStorage.removeItem("chatClosed");
    }
  });

  // auto-show chatbot only if not closed and just logged in
  const chatClosed = localStorage.getItem("chatClosed");
  const justLoggedIn = sessionStorage.getItem("justLoggedIn");

  const chatMessagesExist =
    JSON.parse(localStorage.getItem("chatMessages") || "[]").length > 0;

  if (!chatClosed && justLoggedIn) {
    windowChat.style.display = "flex";
    windowChat.style.flexDirection = "column";
    if (!chatMessagesExist) {
      addMessage("Hi there! How can I help you today?");
    }
    sessionStorage.removeItem("justLoggedIn"); // only pop once after login
  }

  // load previous messages if any
  loadMessages();

  // send chatbot message
  async function sendChatMessage() {
    const text = input.value.trim();
    if (!text) return;
    addMessage(text, false);
    input.value = "";

    try {
      const resp = await fetch("http://127.0.0.1:5000/chatbot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      const data = await resp.json();
      addMessage(data.reply || "Sorry, I didn't understand that.");
    } catch (err) {
      console.error(err);
      addMessage("Error connecting to chatbot backend.", true);
    }
  }

  sendBtn.addEventListener("click", sendChatMessage);
  input.addEventListener("keypress", (e) => {
    if (e.key === "Enter") sendChatMessage();
  });
});
