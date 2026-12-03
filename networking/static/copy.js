const copyStatus = document.getElementById("copy-status");

for (const button of document.querySelectorAll("button[data-copy]")) {
  button.hidden = false;
  button.addEventListener("click", async () => {
    const text = document.getElementById(button.dataset.copy);
    try {
      await navigator.clipboard.writeText(text.value);
      copyStatus.textContent = "Texto copiado.";
    } catch {
      text.focus();
      text.select();
      copyStatus.textContent = "Texto seleccionado. Cópialo con Ctrl+C o con el menú del navegador.";
    }
  });
}

document.querySelector("[role='alert'][tabindex='-1']")?.focus();
