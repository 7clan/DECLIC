# Arabic support (draft)
Arabic (العربية الفصحى) is the third locale, selected by cycling FR → EN → AR. The UI uses right-to-left direction while scientific coordinates and equations remain left-to-right. Legacy untranslated strings fall back to English; existing course sources remain in their original language.
 
Optional local voice: install Piper voice `ar_JO-kareem-medium` via `python -m piper.download_voices --data-dir voices ar_JO-kareem-medium`. Arabic streaming recognition: download https://alphacephei.com/vosk/models/vosk-model-ar-mgb2-0.4.zip (318 MB), extract to speech-models, or configure DECLIC_VOSK_AR. Browser speech uses ar-LB, subject to browser/provider support. Arabic OCR requires the Tesseract ara language pack and DECLIC_OCR_LANG=fra+eng+ara. 
The Arabic acceptance workflow checks RTL persistence, virtual-microphone recognition, live AI generation, original narration, conceptual statics questions and switching back to FR/EN. It does not validate dialect accuracy, Arabic handwriting, or every UI label.
No merge without explicit permission.
