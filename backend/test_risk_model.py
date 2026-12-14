import joblib
import pandas as pd

MODEL_PATH = "models/risk_model_v2.pkl"


def main():
    print("Loading risk model...")

    saved_data = joblib.load(MODEL_PATH)
    model = saved_data["model"]
    feature_cols = saved_data["feature_cols"]

    print("Model loaded successfully.")
    print("Expected features:", feature_cols)

    input_data = {
        "people_count": 18,
        "area_m2": 120.0,
        "density": 18 / 120.0,
        "density_change": 0.0,
        "zone_type_entrance_exit": 0,
        "zone_type_narrow_passage": 0,
        "zone_type_open_area": 1,
    }

    sample = pd.DataFrame(
        [[input_data[col] for col in feature_cols]],
        columns=feature_cols,
    )

    prediction = model.predict(sample)[0]

    print("\nTest input:")
    print(sample.to_string(index=False))
    print("\nPredicted risk class:", prediction)

    if hasattr(model, "predict_proba"):
        probabilities = model.predict_proba(sample)[0]
        print("Class probabilities:")
        for label, probability in zip(model.classes_, probabilities):
            print(f"  {label}: {probability:.3f}")


if __name__ == "__main__":
    main()
