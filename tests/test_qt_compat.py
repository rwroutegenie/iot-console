import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "src"

UI_MODULES = [
    "iot_console.desktop.qt_compat",
    "iot_console.desktop.icons",
    "iot_console.desktop.tree_widget",
    "iot_console.desktop.browser_pane",
    "iot_console.desktop.dialogs",
    "iot_console.desktop.main_window",
    "iot_console.desktop.app",
]


def available(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except ImportError:
        return False


def run_python(code: str, **extra_env: str):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(APP_DIR)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.pop("IOT_CONSOLE_QT_API", None)
    env.update(extra_env)
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize(
    ("api", "package", "expected"),
    [("pyqt6", "PyQt6.QtWebEngineWidgets", "PyQt6"), ("pyqt5", "PyQt5.QtWebEngineWidgets", "PyQt5")],
)
def test_all_ui_modules_import(api, package, expected):
    if not available(package):
        pytest.skip(package + " is not installed")
    code = (
        "import importlib\n"
        "for name in {!r}:\n"
        "    importlib.import_module(name)\n"
        "from iot_console.desktop import qt_compat\n"
        "print(qt_compat.QT_API)\n"
    ).format(UI_MODULES)
    result = run_python(code, IOT_CONSOLE_QT_API=api)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == expected


def test_falls_back_to_pyqt5_when_pyqt6_missing():
    if not available("PyQt5.QtWebEngineWidgets"):
        pytest.skip("PyQt5 is not installed")
    code = (
        "import sys\n"
        "sys.modules['PyQt6'] = None\n"
        "from iot_console.desktop import qt_compat\n"
        "print(qt_compat.QT_API)\n"
    )
    result = run_python(code)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "PyQt5"


def test_prefers_pyqt6():
    if not available("PyQt6.QtWebEngineWidgets"):
        pytest.skip("PyQt6 is not installed")
    result = run_python("from iot_console.desktop import qt_compat\nprint(qt_compat.QT_API)\n")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "PyQt6"


def test_tree_model_and_dialog_smoke():
    if not available("PyQt6.QtWebEngineWidgets") and not available("PyQt5.QtWebEngineWidgets"):
        pytest.skip("no Qt binding installed")
    code = (
        "from iot_console.desktop.qt_compat import create_application\n"
        "app = create_application([])\n"
        "from iot_console.core.models import Device\n"
        "from iot_console.core.store import DeviceStore\n"
        "from iot_console.core.tree import TreeService\n"
        "from iot_console.desktop.tree_widget import DeviceTreeModel, DeviceTreeView\n"
        "from iot_console.desktop.dialogs import DeviceDialog, DiscoveryDialog, HelpDialog, ScanDialog\n"
        "store = DeviceStore(':memory:')\n"
        "tree = TreeService(store)\n"
        "group = tree.add_group('Lounge')\n"
        "tree.add_device(Device(name='Strip', host='10.0.0.5', group_id=group.id))\n"
        "model = DeviceTreeModel()\n"
        "model.reload(tree.build(), {})\n"
        "assert model.rowCount() == 1 and model.item(0).rowCount() == 1\n"
        "view = DeviceTreeView()\n"
        "view.setModel(model)\n"
        "from iot_console.desktop.qt_compat import QtNetwork, qenum\n"
        "proxy = QtNetwork.QNetworkProxy.applicationProxy().type()\n"
        "assert proxy == qenum(QtNetwork.QNetworkProxy, 'ProxyType', 'NoProxy')\n"
        "assert not QtNetwork.QNetworkProxyFactory.usesSystemConfiguration()\n"
        "device_dialog = DeviceDialog(tree.build())\n"
        "assert device_dialog.resolve_button.text() == 'Resolve hostname'\n"
        "discovery = DiscoveryDialog(tree.build(), [])\n"
        "assert discovery.list.count() == 0\n"
        "scan = ScanDialog(tree.build(), [])\n"
        "assert '/' in scan.subnet.text()\n"
        "help_dialog = HelpDialog()\n"
        "assert help_dialog.pages.count() >= 7\n"
        "print('ok', flush=True)\n"
        "import os\n"
        "os._exit(0)  # skip Qt teardown ordering crashes at interpreter exit\n"
    )
    result = run_python(code)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("ok")


def test_tree_keeps_collapsed_groups_collapsed_across_reloads():
    if not available("PyQt6.QtWebEngineWidgets") and not available("PyQt5.QtWebEngineWidgets"):
        pytest.skip("no Qt binding installed")
    code = (
        "from iot_console.desktop.qt_compat import create_application\n"
        "app = create_application([])\n"
        "from iot_console.core.models import Device\n"
        "from iot_console.core.store import DeviceStore\n"
        "from iot_console.core.tree import TreeService\n"
        "from iot_console.desktop.tree_widget import DeviceTreeModel, DeviceTreeView\n"
        "store = DeviceStore(':memory:')\n"
        "tree = TreeService(store)\n"
        "group = tree.add_group('Lounge')\n"
        "tree.add_device(Device(name='Strip', host='10.0.0.5', group_id=group.id))\n"
        "model = DeviceTreeModel()\n"
        "view = DeviceTreeView()\n"
        "view.setModel(model)\n"
        "def reload():\n"
        "    model.reload(tree.build(), {})\n"
        "    view.apply_expansion()\n"
        "reload()\n"
        "index = model.index(0, 0)\n"
        "assert view.isExpanded(index)\n"
        "view.collapse(index)\n"
        "reload()\n"
        "assert not view.isExpanded(model.index(0, 0))\n"
        "view.expand(model.index(0, 0))\n"
        "reload()\n"
        "assert view.isExpanded(model.index(0, 0))\n"
        "print('ok', flush=True)\n"
        "import os\n"
        "os._exit(0)\n"
    )
    result = run_python(code)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("ok")
