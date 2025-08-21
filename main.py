import pandas as pd

# Load the CSV file into a dataframe
df = pd.read_csv("Pedestrian_Counting_System_Monthly_counts_per_hour_may_2009_to_14_dec_2022.csv")

# Filter for entries with year = 2022
df_2022 = df[df["Year"] == 2022]

# Save the filtered dataframe to a new CSV file
df_2022.to_csv("data2.csv", index=False)