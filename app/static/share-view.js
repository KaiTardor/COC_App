for (const button of document.querySelectorAll("[data-report-share]:not([data-share-ready])")) {
  button.dataset.shareReady = "true";
  button.addEventListener("click", async () => {
    const url = new URL(button.dataset.publicUrl || window.location.href);
    url.search = button.dataset.reportShare;
    url.hash = "";
    const status = button.parentElement.querySelector("[role=status]");
    const input = button.parentElement.querySelector("input");
    try {
      await navigator.clipboard.writeText(url.href);
    } catch {
      input.hidden = false;
      input.value = url.href;
      input.select();
      if (!document.execCommand("copy")) {
        status.textContent = "";
        return;
      }
    }
    input.hidden = true;
    button.focus();
    status.textContent = button.dataset.copied;
  });
}
