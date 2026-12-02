from relaygate.portal.server import _DASHBOARD_HTML


def test_portal_exposes_accessible_light_and_dark_theme_controls():
    assert 'id="theme-light"' in _DASHBOARD_HTML
    assert 'id="theme-dark"' in _DASHBOARD_HTML
    assert 'aria-label="Use light theme"' in _DASHBOARD_HTML
    assert 'aria-label="Use dark theme"' in _DASHBOARD_HTML
    assert 'aria-pressed' in _DASHBOARD_HTML


def test_portal_theme_supports_hover_preview_and_persisted_selection():
    assert "addEventListener('mouseenter'" in _DASHBOARD_HTML
    assert "addEventListener('mouseleave'" in _DASHBOARD_HTML
    assert "localStorage.setItem('relaygate-theme'" in _DASHBOARD_HTML
    assert "localStorage.getItem('relaygate-theme'" in _DASHBOARD_HTML
