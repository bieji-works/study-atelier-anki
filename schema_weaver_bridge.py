"""Open the integrated Schema Weaver review dock from the Synapse launcher."""
from . import schema_weaver

from aqt import mw
from aqt.utils import tooltip


def toggle_schema_weaver():
    addon = schema_weaver
    if addon is None:
        tooltip("Schema Weaver 未加载，请重启 Anki。")
        return
    if not mw or mw.state != "review":
        tooltip("请进入卡片复习界面，再打开 Schema Weaver。")
        return
    dock = getattr(addon, "left_dock", None)
    config = getattr(addon, "config", None)
    if dock is None or not isinstance(config, dict):
        tooltip("Schema Weaver 尚未完成初始化，请重启 Anki 后再试。")
        return
    visible = not dock.isVisible()
    config[addon.SHOW_LEFT_TREE] = visible
    dock.setVisible(visible)
    if visible:
        dock.raise_()
        reviewer = getattr(mw, "reviewer", None)
        card = getattr(reviewer, "card", None)
        if card:
            addon.update_tag_trees_immediate(card)
        getattr(addon.left_tree, "schedule_auto_fit", lambda *_: None)(60)
