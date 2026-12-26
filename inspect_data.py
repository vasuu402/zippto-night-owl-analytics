import os
import pandas as pd

folder = r"c:\Users\vaths\Downloads\zippto night owl project"

print("ZIPPO NIGHT OWL - DATASET INSPECTION")

if not os.path.exists(folder):
    print("Dataset folder not found!")
else:
    for file in os.listdir(folder):
        path = os.path.join(folder, file)

        print("\nFile:", file)

        if file.endswith(".csv"):
            df = pd.read_csv(path)
            print("Rows and columns:", df.shape)
            print("Columns:", df.columns.tolist())

        elif file.endswith(".xlsx"):
            df = pd.read_excel(path)
            print("Rows and columns:", df.shape)
            print("Columns:", df.columns.tolist())

print("\nInspection completed.")