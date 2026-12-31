"use strict";

const dialog = document.getElementById("action-confirmation");
const message = document.getElementById("confirmation-message");
const confirmButton = document.getElementById("confirmation-button");
let pending = null;
let approvedForm = null;

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form === approvedForm || form === dialog.querySelector("form")) return;
  const submitter = event.submitter;
  const action = submitter?.name === "action" ? submitter.value : form.elements.namedItem("action")?.value;
  const destructive = /^(delete|archive|clear)(_|$)/.test(action ?? "");
  const prompt = submitter?.dataset.confirm || form.dataset.confirm ||
    (destructive ? "Continue with this change?" : "");
  if (!prompt) return;
  event.preventDefault();
  pending = { form, submitter };
  message.textContent = prompt;
  confirmButton.classList.toggle("btn-danger", destructive);
  confirmButton.textContent = destructive ? "Confirm change" : "Confirm";
  dialog.returnValue = "";
  dialog.showModal();
});

dialog.addEventListener("close", () => {
  if (!pending) return;
  const { form, submitter } = pending;
  pending = null;
  if (dialog.returnValue !== "confirm") return;
  approvedForm = form;
  try {
    form.requestSubmit(submitter ?? undefined);
  } finally {
    approvedForm = null;
  }
});
