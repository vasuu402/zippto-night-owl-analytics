import pandas, numpy, matplotlib, seaborn, scipy, statsmodels, openpyxl, sqlalchemy, streamlit

packages = {
    "pandas":      pandas.__version__,
    "numpy":       numpy.__version__,
    "matplotlib":  matplotlib.__version__,
    "seaborn":     seaborn.__version__,
    "scipy":       scipy.__version__,
    "statsmodels": statsmodels.__version__,
    "openpyxl":    openpyxl.__version__,
    "sqlalchemy":  sqlalchemy.__version__,
    "streamlit":   streamlit.__version__,
}

print("All packages imported successfully.\n")
for name, ver in packages.items():
    print(f"  {name:<14} {ver}")
