"""
Build static GitHub Pages index.html for sri-approval from apps_script_approval/src.

This compiles all HTML/CSS/JS partials from apps_script_approval/src into a single
self-contained index.html hosted on GitHub Pages (https://alfab3t.github.io/sri-approval/),
calling Google Apps Script doPost() via fetch(..., { credentials: "omit" }) so mobile
browsers never send conflicting Google multi-account cookies or render Drive HTML errors.
"""

from pathlib import Path
import re

APPS_SCRIPT_URL = (
    "https://script.google.com/macros/s/"
    "AKfycbx_xJCIDs8vf9MKSO4o-1h_6CqZOvzoGysb6OEAqtpHM3_n87CBWQ9IH3_piKHke3_GMw/exec"
)

HERE = Path(__file__).resolve().parent
SRC_DIR = HERE.parent / "apps_script_approval" / "src"
INDEX_SRC = SRC_DIR / "Index.html"
OUT_HTML = HERE / "index.html"

RPC_METHODS = [
    "refreshCaptcha",
    "loginUser",
    "logoutUser",
    "fetchWorkspaceState",
    "fetchDocumentDetail",
    "saveDraft",
    "deleteDraft",
    "sendSubmission",
    "decideSubmission",
    "exportApprovedReport",
]

RUNTIME_SHIM = """  <script>
    (function () {
      // Ganti URL di bawah ini jika Deployment ID Google Apps Script berubah di masa depan.
      var APPS_SCRIPT_URL = "__APPS_SCRIPT_URL__";
      var RPC_METHODS = __RPC_METHODS__;

      function normalizeRole(val) {
        var r = String(val || "").trim().toUpperCase();
        if (r === "KASI") return "KASIE";
        if (r === "ENGINEER" || r === "KASIE" || r === "KADEP") return r;
        return "";
      }

      var params = new URLSearchParams(window.location.search || "");
      var bootObj = {
        qrContext: {
          pp: String(params.get("pp") || "").trim(),
          modul: String(params.get("modul") || "").trim().toUpperCase(),
          role: normalizeRole(params.get("role")),
          tire: String(params.get("tire") || "").trim(),
          judgment: String(params.get("judgment") || "").trim()
        },
        captcha: null
      };
      var bootEl = document.getElementById("app-boot");
      if (bootEl) {
        bootEl.textContent = JSON.stringify(bootObj);
      }

      function invokeRpc(fnName, args, state) {
        fetch(APPS_SCRIPT_URL, {
          method: "POST",
          mode: "cors",
          credentials: "omit",
          redirect: "follow",
          headers: {
            "Content-Type": "text/plain;charset=utf-8"
          },
          body: JSON.stringify({
            fn: fnName,
            args: Array.prototype.slice.call(args || [])
          })
        })
          .then(function (resp) {
            if (!resp.ok) {
              throw new Error("HTTP " + resp.status);
            }
            return resp.text();
          })
          .then(function (rawText) {
            var parsed;
            try {
              parsed = JSON.parse(rawText);
            } catch (e) {
              throw new Error("Respons server bukan JSON yang valid.");
            }
            if (!parsed || parsed.ok !== true) {
              throw new Error((parsed && parsed.error) ? parsed.error : "Permintaan gagal.");
            }
            if (typeof state.onSuccess === "function") {
              state.onSuccess(parsed.data, state.userObject);
            }
          })
          .catch(function (err) {
            if (typeof state.onFailure === "function") {
              state.onFailure(err instanceof Error ? err : new Error(String(err)), state.userObject);
            }
          });
      }

      function createRunner(state) {
        var s = state || { onSuccess: null, onFailure: null, userObject: undefined };
        var runner = {
          withSuccessHandler: function (fn) {
            return createRunner({ onSuccess: fn, onFailure: s.onFailure, userObject: s.userObject });
          },
          withFailureHandler: function (fn) {
            return createRunner({ onSuccess: s.onSuccess, onFailure: fn, userObject: s.userObject });
          },
          withUserObject: function (obj) {
            return createRunner({ onSuccess: s.onSuccess, onFailure: s.onFailure, userObject: obj });
          }
        };
        for (var i = 0; i < RPC_METHODS.length; i++) {
          (function (methodName) {
            runner[methodName] = function () {
              invokeRpc(methodName, arguments, s);
            };
          })(RPC_METHODS[i]);
        }
        return runner;
      }

      window.google = window.google || {};
      window.google.script = window.google.script || {};
      window.google.script.run = createRunner();
    })();
  </script>"""


def resolve_includes(text: str) -> str:
    pattern = re.compile(r"<\?!=\s*include\(['\"]([^'\"]+)['\"]\)\s*\?>")

    def repl(match: re.Match) -> str:
        rel = match.group(1)
        part_path = SRC_DIR / (rel + ".html")
        if not part_path.exists():
            raise FileNotFoundError(f"Missing include partial: {part_path}")
        return part_path.read_text(encoding="utf-8")

    return pattern.sub(repl, text)


def main() -> None:
    src_html = INDEX_SRC.read_text(encoding="utf-8")
    expanded = resolve_includes(src_html)

    import json

    shim = (
        RUNTIME_SHIM.replace("__APPS_SCRIPT_URL__", APPS_SCRIPT_URL).replace(
            "__RPC_METHODS__", json.dumps(RPC_METHODS)
        )
    )

    boot_tag = '<div id="app-boot" style="display:none;"><?= initialBootJson ?></div>'
    if boot_tag not in expanded:
        raise RuntimeError("Could not find #app-boot placeholder in Index.html")

    expanded = expanded.replace(
        boot_tag,
        '<div id="app-boot" style="display:none;">{}</div>\n' + shim,
        1,
    )

    # Guard against any leftover GAS scriptlet tags.
    leftover = re.findall(r"<\?[!=]?.*?\?>", expanded)
    if leftover:
        raise RuntimeError(f"Unresolved Apps Script tags remain: {leftover[:5]}")

    OUT_HTML.write_text(expanded, encoding="utf-8")
    print(f"Built {OUT_HTML} ({len(expanded)} bytes)")


if __name__ == "__main__":
    main()
