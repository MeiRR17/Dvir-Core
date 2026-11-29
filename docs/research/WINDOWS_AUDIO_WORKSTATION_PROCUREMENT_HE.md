# תחנת Windows זולה והפרדת הקלטה מעיבוד
סטטוס: מחקר בלבד, 2026-11-29. ללא רכש, התקנה או שינוי Music.
## מיקום ותפקידים
למעלה תחנת Windows קבועה, מסך 34UW, Logitech ומיקרופון RODE NT1 5th Gen; למטה M1 Max שרת AI ו-Music processing, Windows Lab, נתב, NAS עתידי. Air M4 נייד ויכול לשמש הקלטה חלופית. הרעיון החדש: capture מקומי בחדר שקט, processing על Mac דרך LAN. לא להעביר אודיו חי דרך RDP או USB-over-IP כברירת מחדל. WAV יבש נשמר מקומית, מועתק בהשלמה לתיקיית ingest מאושרת, checksum, מזהה session, sample rate/bit depth, מניעת כפילות, תוצאות חוזרות לתיקיית output. אין להעלות הקלטות אישיות ל-GitHub. אין שינוי DAW או Music ללא בדיקה; GarageBand ו-AU נשארים על Mac; Waveform Free או כלי capture תואם Windows מועמד. RODE תומך USB ודרייבר ASIO ייעודי ל-32-bit float ב-Windows, בכפוף ל-DAW תואם, firmware ודרייבר; לבדוק monitoring קווי, latency ו-dropouts. אין להבטיח pitch correction חי מרוחק. חלופה: להקליט ב-Air ללא מאוורר או במק למטה במצב recording שמונע משימות AI כבדות. אין מדידות רעש.
## רכש
יעד 16GB ניתן להרחבה ל-32GB, SSD 512GB, i5-10500T או חדש יותר, Ethernet 1GbE לפחות, DP תואם למסך, Windows 11 נתמך רשמית. i5-8500T מינימום אם זול משמעותית. דגמי יעד HP EliteDesk 800 G6 Mini, Dell OptiPlex 7080 Micro, Lenovo M920q Tiny, M70q Gen 3. מחירי יעד לא מאומתים: 600–900 ש״ח דור 8–9, 800–1100 דור 10, 1100–1500 דור 12. קטלוג ITOutlet נמצא באינדקס אך הדף המלא לא נפתח; לא אומתו מלאי, מחירים, מפרט יחידה, אחריות. אין חובה Mini אם SFF שקט וזול יותר. Windows 10 תמיכה רגילה הסתיימה 14.10.2025; לא מומלץ לרכוש מחשב שאינו תומך Windows 11; לבדוק ESU או מהדורת LTSC חוקית אם נדרש 10, לא להניח זכאות. לשמור סינון. בדיקת DPC latency, USB, רעש, מסך, RAM, SSD SMART, TPM, רישיון, אחריות לפני רכש.
## מקורות
https://www.itoutlet.co.il/160553-מחשבים-נייחים-
https://www.microsoft.com/en-us/windows/end-of-support
https://help.rode.com/hc/en-us/articles/7416681704463-NT1-5th-Gen-ASIO-Driver
https://rode.com/en-gb/user-guides/nt1-5th-generation
