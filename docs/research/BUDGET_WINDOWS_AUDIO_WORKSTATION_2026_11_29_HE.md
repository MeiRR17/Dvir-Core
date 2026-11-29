# תחנת עבודה Windows זולה והפרדת הקלטה מעיבוד AI
2026-11-29. תכנון בלבד. מעדכן WINDOWS_WORKSTATION_HE.md; אין רכש, התקנה, שינוי ב-Music או מימוש.
## דרישות
תחנת Windows קבועה ושקטה למעלה, מסך 34UW ו-Logitech; Air M4 נייד בלבד; M1 Max 64GB למטה כ-AI ו-Music processing; Windows Lab למטה. NAS עתידי. סינון קיים ללא עקיפה. מינימום i5-8500(T), 16GB, SSD 256GB, DisplayPort, 1GbE; יעד i5-10500(T) או 10400(T) ומעלה, 32GB ניתנים לשדרוג, NVMe 512GB+, 2.5GbE אופציונלי. בדיקת רעש, DPC latency, USB, רזולוציה/Hz, TPM 2.0, Secure Boot, רישיון ואחריות. Windows 10 תמיכה רגילה הסתיימה 2025-10-14; ESU רק לפי זכאות והרשמה; עדיפות Windows 11 נתמך, לא חומרה הדורשת עקיפת דרישות. אין לקבע Windows 10 ללא אימות סינון ותמיכה.
## מחקר שוק
קטלוג IT Outlet הממוין לא נפתח ישירות; תוצאות אינדוקס חלקיות בלבד. HP EliteDesk 800 G6 Mini i5/16GB/256GB מופיע 1900 ש״ח; Lenovo M70q Gen3 Tiny i5 דור 12/16GB/512GB 2000 ש״ח. לא אומתו מלאי, הנחות או SKU מעבד. חיפוש השוואתי: Dell 7070 Micro 8GB/256GB דור 8 לפי כותרת 855 ש״ח (לבדוק אי התאמה בין דגם לכותרת); Lenovo M720q i5/16GB/256GB 1029 ש״ח; M920q i5/16GB/256GB 1190 ש״ח; Lenovo M80q דור 10 1349 ש״ח (זיכרון/SSD לא אומתו); Dell 7060 MT i7/16GB/480GB ב-IT Outlet 1200 ש״ח. מחירי חיפוש בלבד, לא הצעות מאומתות. יעד תקציבי 800–1200 ש״ח לדור 8–9 עם 16GB או 1200–1500 לדור 10 עם 16GB ומעלה. השווה מחיר סופי כולל שדרוג RAM/SSD, אחריות ומשלוח. אין צורך GPU ייעודי. אם חסכון חשוב, SFF עסקי הוא חלופה ל-Mini.
## Music
RØDE NT1 5th Gen יכול להקליט ישירות ב-Windows עם דרייבר ASIO רשמי ו-DAW תואם; 32-bit float בכפוף לתאימות. החלופה המועדפת למחקר: הקלטה מקומית ב-Windows למעלה, WAV מקורי על SSD, העברה מאומתת ברשת פרטית (SMB/SFTP) ל-M1 Max, עיבוד MLX/תמלול/מיקס/מאסטר לפי יכולת, החזרת renders/stems. אין להזרים מיקרופון דרך RDP כברירת מחדל. אין להעביר raw audio או private voice models ל-GitHub; רק קוד ומסמכים. אין שינוי בצנרת Music קיימת; AGENTS.md ב-Music main נבדק, מחייב אימות חומרה ותוצאות האזנה. אם DAW/plugin ספציפי macOS-only, חלופה: הקלטה ישירות ב-Air בעת הצורך או בעמדת Mac למטה עם עצירת AI כבדה בזמן הקלטה. בדיקות קבלה עתידיות: 10–30 דקות הקלטה ללא dropouts, DPC/ASIO buffer, monitoring עם אוזניות חוטיות, קצב דגימה עקבי, checksum ושחזור, תאימות קבצי stems. לא להניח תאימות פרויקט GarageBand/Logic ל-Windows. 
## מקורות
https://www.itoutlet.co.il/160553-מחשבים-נייחים-
https://www.itoutlet.co.il/160553-מחשבים-נייחים-/239373
https://www.microsoft.com/en-us/windows/end-of-support
https://help.rode.com/hc/en-us/articles/7416681704463-NT1-5th-Gen-ASIO-Driver
https://rode.com/en-int/products/nt1-5th-generation
