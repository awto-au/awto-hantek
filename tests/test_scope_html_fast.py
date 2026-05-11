import pathlib
import unittest


class TestScopeHtmlFast(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        repo_root = pathlib.Path(__file__).resolve().parent.parent
        cls.scope_html = (repo_root / "scope.html").read_text(encoding="utf-8")

    def test_specs_panel_is_behind_button(self) -> None:
        self.assertIn('id="specToggleBtn"', self.scope_html)
        self.assertIn('id="specsPanel" class="specs-panel hidden"', self.scope_html)
        self.assertIn('aria-expanded="false"', self.scope_html)

    def test_specs_panel_has_toggle_logic(self) -> None:
        self.assertIn("function toggleSpecsPanel", self.scope_html)
        self.assertIn('panel.classList.toggle("hidden", !shouldOpen);', self.scope_html)
        self.assertIn('btn.setAttribute("aria-expanded", shouldOpen ? "true" : "false");', self.scope_html)

    def test_specs_panel_updates_from_runtime_data(self) -> None:
        self.assertIn("function updateSpecsDisplay()", self.scope_html)
        self.assertIn("const rate = getCurrentMeasuredRate();", self.scope_html)
        self.assertIn('rateEl.textContent = `2.4 MSa/s (burst,1ch) / ${rate} Sa/s (roll,${nCh}ch) ⚠`;', self.scope_html)

    def test_self_test_panel_exists(self) -> None:
        self.assertIn('id="selfTestPanel"', self.scope_html)
        self.assertIn('id="selfTestStatus"', self.scope_html)
        self.assertIn("function startSelfTest(", self.scope_html)
        self.assertIn("function showSelfTestResult(", self.scope_html)
        self.assertIn("function handleSelfTestResult(", self.scope_html)

    def test_self_test_triggered_on_stream_started(self) -> None:
        self.assertIn("startSelfTest(msg.rate)", self.scope_html)
        self.assertIn('msg.type === "self_test_result"', self.scope_html)
        self.assertIn("handleSelfTestResult(msg)", self.scope_html)


if __name__ == "__main__":
    unittest.main()
