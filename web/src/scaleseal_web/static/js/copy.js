/* Copy a letter to the clipboard. */
(function () {
  "use strict";
  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      var target = document.querySelector(button.getAttribute("data-copy"));
      var status = document.querySelector("[data-copy-status]");
      if (!target) return;
      var text = target.value || target.textContent;
      function done(ok) { if (status) status.textContent = ok ? "Copied. Paste it into an email or the agency's form." : "Select the text and copy it with Ctrl+C or Cmd+C."; }
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
      } else {
        target.select();
        try { done(document.execCommand("copy")); } catch (e) { done(false); }
      }
    });
  });
})();
