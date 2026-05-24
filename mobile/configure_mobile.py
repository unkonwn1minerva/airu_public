import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-id", required=True, help="ex: com.airu.voiceedition")
    parser.add_argument("--app-name", required=True, help="ex: AIRU Voice")
    parser.add_argument("--server-url", required=True, help="ex: https://airu.yourdomain.com")
    args = parser.parse_args()

    if not args.server_url.startswith("https://"):
        raise SystemExit("server-url must start with https://")

    config_path = Path(__file__).resolve().parent / "capacitor.config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))

    config["appId"] = args.app_id.strip()
    config["appName"] = args.app_name.strip()
    config.setdefault("server", {})
    config["server"]["url"] = args.server_url.strip().rstrip("/")
    config["server"]["cleartext"] = False

    config_path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("Updated mobile/capacitor.config.json")
    print(f"appId: {config['appId']}")
    print(f"appName: {config['appName']}")
    print(f"server.url: {config['server']['url']}")


if __name__ == "__main__":
    main()

