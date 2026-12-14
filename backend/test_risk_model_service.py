from risk_model_service import predict_crowd_risk

test_input = {
    "people_count": 18,
    "area_m2": 120.0,
    "density_change": 0.0,
    "zone_type": "open_area",
}

result = predict_crowd_risk(test_input)

print("Risk model service test:")
for key, value in result.items():
    print(f"{key}: {value}")
