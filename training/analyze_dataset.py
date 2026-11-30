"""
Gesture dataset analyser (the None class excluded).
Reads every CSV in a folder and prints the class distribution.
"""

import os
import sys
import pandas as pd
from collections import Counter

# ------------------------------------------------------------
# Class code -> symbol
# ------------------------------------------------------------
cp1251_to_unicode = {
    224: 'а', 225: 'б', 226: 'в', 227: 'г', 228: 'д', 229: 'е',
    230: 'ж', 231: 'з', 232: 'и', 233: 'й', 234: 'к', 235: 'л',
    236: 'м', 237: 'н', 238: 'о', 239: 'п', 240: 'р', 241: 'с',
    242: 'т', 243: 'у', 244: 'ф', 245: 'х', 246: 'ц', 247: 'ч',
    248: 'ш', 249: 'щ', 250: 'ъ', 251: 'ы', 252: 'ь', 253: 'э',
    254: 'ю', 255: 'я'
}

CLASSES = {}
CLASSES.update(cp1251_to_unicode)
CLASSES.update({49: '1', 50: '2', 51: '3', 52: '4', 53: '5'})
CLASSES[76] = 'Like'     # L
CLASSES[68] = 'Dislike'  # D
CLASSES[32] = 'None'     # space (excluded)

# ------------------------------------------------------------
def load_all_csvs(directory):
    csv_files = [f for f in os.listdir(directory) if f.endswith('.csv')]
    if not csv_files:
        print(f"No CSV files in '{directory}'")
        sys.exit(1)
    dfs = []
    for file in csv_files:
        path = os.path.join(directory, file)
        try:
            df = pd.read_csv(path)
            dfs.append(df)
        except Exception as e:
            print(f"Error reading {file}: {e}")
    if not dfs:
        print("No CSV could be loaded")
        sys.exit(1)
    return pd.concat(dfs, ignore_index=True)

def analyze(df):
    counter = Counter(df['Target'])

    # Leave the None class (code 32) out of the statistics
    # Comment out the next line to see None in the report
    if 32 in counter:
        del counter[32]

    total = sum(counter.values())
    num_classes = len(counter)
    if total == 0:
        print("Nothing to show (maybe every sample is None).")
        return

    sorted_counts = counter.most_common()
    max_count = sorted_counts[0][1]

    BAR_WIDTH = 50

    print("\n" + "=" * 80)
    print("           CLASS DISTRIBUTION IN THE DATASET (without None)")
    print("=" * 80)
    print(f"Samples (without None): {total}")
    print(f"Classes: {num_classes}")
    print(f"Mean per class: {total / num_classes:.1f}")
    print(f"Median per class: {sorted_counts[len(sorted_counts)//2][1]}")
    print(f"Min / max samples: {sorted_counts[-1][1]} / {max_count}")
    print("=" * 80)
    print(f"{'Class':<10} {'Code':<6} {'Count':<8} {'Percent':<8} {'Histogram'}")
    print("-" * 80)

    for code, count in sorted_counts:
        name = CLASSES.get(code, f"code{code}")
        percent = (count / total) * 100
        bar_len = int((count / max_count) * BAR_WIDTH) if max_count > 0 else 0
        bar = '█' * bar_len
        print(f"{name:<10} {code:<6} {count:<8} {percent:5.1f}%   {bar}")

    print("=" * 80)

    # Missing classes (except None)
    all_expected = set(CLASSES.keys()) - {32}
    missing = all_expected - set(counter.keys())
    if missing:
        print("\nClasses missing from the dataset:")
        for code in sorted(missing):
            name = CLASSES[code]
            print(f"  {name} (code {code})")
    else:
        print("\nEvery expected class (except None) is present.")

if __name__ == "__main__":
    data_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "datasets")
    if not os.path.isdir(data_dir):
        print(f"Folder '{data_dir}' not found. Point to an existing folder with CSV files.")
        sys.exit(1)

    print(f"Analysing CSV files in: {data_dir}")
    df = load_all_csvs(data_dir)
    analyze(df)