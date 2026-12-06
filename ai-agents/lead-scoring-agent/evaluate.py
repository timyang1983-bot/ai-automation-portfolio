"""Compare output/results.csv with hand-made expected labels (author's own judgement on the sample data)."""
import pandas as pd, os
h = os.path.dirname(os.path.abspath(__file__))
r = pd.read_csv(f"{h}/output/results.csv"); e = pd.read_csv(f"{h}/data/expected_labels.csv")
m = r.merge(e, on="lead_id"); ok = (m.category == m.expected_category)
print(f"exact category match: {ok.sum()}/{len(m)} = {ok.mean():.0%}")
print(m.loc[~ok, ["lead_id", "category", "expected_category"]].to_string(index=False))
