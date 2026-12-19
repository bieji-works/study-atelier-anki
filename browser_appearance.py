"""Browser appearance compatibility stubs (Start Page is rendered locally)."""


def is_home_url(_url: str) -> bool:
    return False


def home_theme_script(_dark: bool) -> str:
    return "(() => {})();"
