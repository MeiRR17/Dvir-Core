# תחנת Windows חסכונית וארכיטקטורת Music
2026-11-29. מחקר בלבד; אין אישור רכש, התקנה או פיתוח.
## דרישות
עמדה קבועה למעלה, מסך 34 UW ו-Logitech קיימים; Air M4 נייד; M1 Max למטה כשרת AI ועיבוד Music; Windows Lab למטה. עדיפות למחיר נמוך, מעבד i5 דור 8 ומעלה בתמיכה רשמית ב-Windows 11, רצוי דור 10/12; 16GB לפחות, הרחבה ל-32GB, SSD 256GB לפחות, רצוי 512GB, DisplayPort מתאים למסך, 1GbE מספיק בתחילה. SFF או Micro בהתאם לרעש ומחיר. אין צורך ב-GPU נפרד. לשמור סינון קיים. Windows 10 רגיל סיים תמיכה 2025-10-14; שימוש זמני רק עם זכאות ESU ועדכונים מתאימים; להעדיף Windows 11 נתמך.
## מועמדים ומחירי יעד (לא מחירים מובטחים)
דור 8 i5-8500/8500T: יעד 600–900 ש״ח; דור 10 i5-10500/10500T: יעד 900–1300; דור 12 i5-12500/T: יעד 1300–1700. ספי כדאיות מוצעים, לא הצעות מאומתות. דגמים: OptiPlex 3060/5060/7060, 3080/5080/7080; HP EliteDesk 800 G4/G6; Lenovo ThinkCentre M720/M920, M70q Gen3. יש לאמת CPU מדויק.
## מחקר חנויות
קטלוג ITOutlet הממוין לא נפתח ישירות; אינדקס חיפוש הציג HP 800 G6 Mini 16/256 ב-1900 ו-Lenovo M70q Gen3 16/512 ב-2000, ללא אימות מחיר בקופה/מלאי. חלופות: P1000 OptiPlex 3060 Micro i5-8500T 16/512 ב-1290 לפי אינדקס; LastPrice P330 Tiny i5 16/256 ב-1090, CPU לא אומת. לא הוכח מחיר מינימום. 
https://www.itoutlet.co.il/160553-מחשבים-נייחים-
https://p1000.co.il/outlet/outletsales.aspx?categoryname=computer_systems_monitors
https://www.lastprice.co.il/c/84/
https://www.microsoft.com/en-us/windows/end-of-support
## Music
הקלטה מקומית בחדר שקט למעלה באמצעות Air M4 הקיים (ללא מאוורר) או Windows workstation עם RØDE NT1 5th Gen USB ו-ASIO רשמי, DAW תואם, אוזניות ו-SSD מקומי. אין צורך להעביר את שרת AI למעלה להקלטה או להזרים אודיו חי ב-RDP. להעביר WAV/stems לאחר סיום ההקלטה דרך LAN מאושר, checksum, לשמור מקור וגיבוי; pipeline של Music על M1 Max מבצע inference/עיבוד/מיקס/mastering, ללא הנחה שפרויקטי DAW או plugins תואמים בין OS. אם נדרש GarageBand או plugin macOS, להקליט ב-Air או להשתמש ב-M1 Max במצב Studio תוך השהיית עומסי AI ובדיקת רעש. להגדיר בעתיד recording priority, resource lock, no audio dropouts. לא להעלות הקלטות גולמיות ל-GitHub; רק קוד ותיעוד. 
מקור: https://rode.com/en-gb/user-guides/nt1-5th-generation
https://help.rode.com/hc/en-us/articles/7416681704463-NT1-5th-Gen-ASIO-Driver
## פתוח
דגם המסך והסינון, תאימות DAW/plugins, benchmark רעש והשהיה, מחיר ומלאי, אחריות, SSD SMART, BIOS lock ו-Windows license. לא בוצעה בדיקה פיזית. 
