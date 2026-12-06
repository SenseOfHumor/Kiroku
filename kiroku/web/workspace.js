// Progressive disclosure is shared by both tools; values survive mode changes.
for (const button of document.querySelectorAll("[data-mode]")) {
  button.addEventListener("click", () => {
    const group = button.closest('[role="group"]');
    const advanced = button.dataset.mode === "advanced";
    document.getElementById(button.dataset.controls).hidden = !advanced;
    for (const sibling of group.querySelectorAll("button")) {
      sibling.setAttribute("aria-pressed", String(sibling === button));
    }
  });
}
const detail = document.getElementById("frame-detail");
document.getElementById("close-frame-detail").onclick = () => detail.close();
detail.addEventListener("click", (event) => {
  if (event.target === detail) detail.close();
});
