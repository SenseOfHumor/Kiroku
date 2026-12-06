from kiroku.engines.whisper import download_model

if __name__ == "__main__":
    print("Downloading Whisper large-v3. This is a one-time download of about 3 GB.")
    print(download_model())
