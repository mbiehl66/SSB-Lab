# Downloading the exact ASR model and Linux-compatible wheels

This ZIP contains a reproducible SSB ASR installer plus a downloader script. It does **not** contain the 145 MB model or the Python wheel files until you run the script on a computer with Internet access.

1. Extract this ZIP to a folder on your Mac or Linux computer.
2. Open Terminal, change into the extracted `SSB_ASR_Offline_Downloader` folder.
3. Execute `bash download_ssb_asr_bundle.command`.
4. Upload **SSB_ASR_Offline_Bundle_Linux_Py313.zip** that appears in the same folder to your IF Audio Processing project.

Requires Python 3 with pip, `curl`, `zip`, Internet access, and sufficient free disk space. The script explicitly downloads wheels for **Linux x86-64 / CPython 3.13**, independent of whether the downloading computer is a Mac. It also downloads all four Whisper model files from the pinned Hugging Face revision and checks their exact SHA-256 hashes from the earlier evaluation. If it errors, the resulting bundle is incomplete—do not upload an unfinished ZIP. The result can exceed 200 MB.

Model files can also be downloaded individually from the official page:
https://huggingface.co/Systran/faster-whisper-base.en/tree/fad79c08a643e3aa623adfae1c1861e50438482d

Package sources: https://pypi.org/project/faster-whisper/1.2.1/ and https://pypi.org/project/ctranslate2/4.8.4/.
