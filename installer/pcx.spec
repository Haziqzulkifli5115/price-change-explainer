# PyInstaller spec: one folder with the Python runtime, every library, the page templates, the prompt
# and the small sample data. No key, no .env, no company data. Build on Windows:
#   pyinstaller installer\pcx.spec --noconfirm
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

hidden = collect_submodules("langgraph") + collect_submodules("langchain_openai") + collect_submodules("tiktoken_ext") + ["waitress"]
datas = [
    ("../src/pcx/web/templates", "pcx/web/templates"),
    ("../src/pcx/web/static", "pcx/web/static"),
    ("../prompts", "prompts"),
    ("../sample_data/sap_exports", "sample_data/sap_exports"),
    ("../sample_data/company_excel", "sample_data/company_excel"),
] + collect_data_files("tiktoken_ext") + collect_data_files("langchain_core")

a = Analysis(["launch.py"], pathex=["../src"], datas=datas, hiddenimports=hidden, excludes=["pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PriceChangeExplainer", console=True)
coll = COLLECT(exe, a.binaries, a.datas, name="PriceChangeExplainer")
