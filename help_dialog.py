# -*- coding: utf-8 -*-

from aqt.qt import QDialog, QVBoxLayout, QLabel, QPushButton, QDialogButtonBox, Qt

try:
    from .locales import _
except ImportError:
    def _(text):  # type: ignore
        return text

HELP_TEXT = """
<h2>Troubleshooting & Manual Removal</h2>
<p>If you are unable to open Anki normally, you can manually disable or remove Study Atelier.</p>

<b>Follow these steps:</b>
<ol>
    <li>Close this window and quit Anki cleanly (or via Activity Monitor on Mac / Task Manager on Windows).</li>
    <li>Open Anki while holding down the <b>Shift key</b>. This temporarily disables all add-ons.</li>
    <li>Go to <b>Tools > Add-ons</b> from the Anki menu.</li>
    <li>Select the add-on from the list and disable or delete it.</li>
    <li>Restart Anki normally.</li>
</ol>
"""

class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Help"))
        self.setMinimumWidth(500)

        layout = QVBoxLayout()

        label = QLabel(_(HELP_TEXT))
        label.setWordWrap(True)
        label.setOpenExternalLinks(True)
        
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        from .locales import translate_standard_buttons
        translate_standard_buttons(button_box)
        button_box.rejected.connect(self.reject)

        layout.addWidget(label)
        layout.addWidget(button_box)

        self.setLayout(layout)
