"""CLI entrypoint to train and version the PARIVESH time-to-approval survival model."""

import json

from app.services.survival_model import train_survival_model


if __name__ == "__main__":
    card = train_survival_model()
    print(json.dumps(card["metrics"], indent=2))
    print(f"Saved model version: {card['version']}")
