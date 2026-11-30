import json
import sys

from app.services.resumes import MAX_UPLOAD, extract_claims, extract_text


def main():
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (45, 50))
    text = extract_text(sys.argv[1], sys.stdin.buffer.read(MAX_UPLOAD + 1))
    if not text.strip():
        raise ValueError("Empty resume extraction")
    print(json.dumps(extract_claims(text)))


if __name__ == "__main__":
    main()
