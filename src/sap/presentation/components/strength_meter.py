"""Password strength meter widget powered by zxcvbn analysis."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QProgressBar, QSizePolicy, QVBoxLayout, QWidget

from sap.apps.vault.core.password import PasswordStrengthReport, analyze_password_strength
from sap.presentation.i18n import Translator
from sap.presentation.themes import ThemePalette, get_palette


class StrengthMeter(QWidget):
    """Displays 0-4 password strength bar, crack-time estimate, and localized guidance."""

    def __init__(
        self,
        translator: Translator,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._palette: ThemePalette = get_palette(theme_name)
        self._last_report: PasswordStrengthReport = analyze_password_strength("")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(4)

        self.progress = QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)

        self.score_label = QLabel(self)
        self.score_label.setWordWrap(True)
        self.score_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        self.feedback_label = QLabel(self)
        self.feedback_label.setObjectName("MutedLabel")
        self.feedback_label.setWordWrap(True)
        self.feedback_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        self.setMinimumWidth(240)

        layout.addWidget(self.progress)
        layout.addWidget(self.score_label)
        layout.addWidget(self.feedback_label)

        self._translator.language_changed.connect(self.retranslate_ui)
        self.update_report(self._last_report)

    def set_theme(self, theme_name: str) -> None:
        """Update palette colors when theme toggles between dark and light."""
        self._palette = get_palette(theme_name)
        self._render()

    def update_for_password(self, password: str) -> PasswordStrengthReport:
        """Evaluate ``password`` via zxcvbn and update meter display."""
        report = analyze_password_strength(password)
        self.update_report(report)
        return report

    def update_report(self, report: PasswordStrengthReport) -> None:
        """Render an existing ``PasswordStrengthReport``."""
        self._last_report = report
        self._render()

    def retranslate_ui(self) -> None:
        """Refresh localized score and hint strings."""
        self._render()

    def _render(self) -> None:
        report = self._last_report
        score = max(0, min(4, report.score))
        percent = (score + 1) * 20 if report.crack_time_display != "instant" else 5
        color = self._palette.score_colors[score]

        self.progress.setValue(percent)
        self.progress.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 4px; }}"
        )

        score_text = self._translator.t(f"strength.score_{score}")
        crack_text = self._translator.t("strength.crack_time", time=report.crack_time_display)
        self.score_label.setText(f"{score_text} — {crack_text}")
        self.score_label.setStyleSheet(f"color: {color}; font-weight: 600;")

        hints: list[str] = []
        if report.warning_code is not None:
            hints.append(self._translator.t(f"strength.warning.{report.warning_code}"))
        for code in report.suggestion_codes:
            hints.append(self._translator.t(f"strength.suggestion.{code}"))
        feedback_text = " ".join(hints)
        self.feedback_label.setText(feedback_text)
        self.feedback_label.setVisible(bool(feedback_text))
