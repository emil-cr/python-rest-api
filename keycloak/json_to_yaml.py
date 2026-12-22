import yaml
import json

with open("realm.yaml", "r") as f:
    data = yaml.safe_load(f)

with open("realm1.json", "w") as f:
    json.dump(data, f, indent=2)


# # Read JSON file
# with open("realm.json", "r") as f:
#     data = json.load(f)

# # Convert and save as YAML
# with open("realm.yaml", "w") as f:
#     yaml.safe_dump(data, f, sort_keys=False, default_flow_style=False, allow_unicode=True)
    