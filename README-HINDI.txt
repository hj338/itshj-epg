ITSHJ INDIA EPG - GitHub Pages + GitHub Actions

KYA MILEGA
- Ek combined XMLTV guide: epg.xml aur compressed epg.xml.gz
- Rolling 7-day window: current time se agle 7 din tak
- JioTV, Tata Play, Airtel Xstream, DishTV aur ZEE5 public XMLTV feeds
- GitHub Actions se automatic build/deploy; manual run bhi available
- Build fail hone par purani published guide replace nahi hogi

GITHUB REPOSITORY
https://github.com/hj338/itshj-epg

FILES UPLOAD
1. ZIP extract karo.
2. Extracted files/folders ko repository ke root me upload karo. Hidden .github folder bhi zaroor upload hona chahiye.
3. GitHub par Add file > Upload files. Folder structure bilkul aisi rahe:
   .github/workflows/update-epg.yml
   scripts/build_epg.py
   README-HINDI.txt
4. Commit changes.
5. Actions tab > Build and publish India EPG > Run workflow.
6. Run successful hone ke baad Settings > Pages me deployment URL dekho.

TIVIMATE URL
https://hj338.github.io/itshj-epg/epg.xml
ya compressed:
https://hj338.github.io/itshj-epg/epg.xml.gz

SCHEDULE
Workflow cron har mahine 1, 4, 7, 10... tareekh ko 00:17 UTC (India me 05:47 IST) chalta hai.
GitHub cron me */3 day-of-month month ke start par reset hota hai; isliye mahine ke aakhri aur pehle run ke beech 3 din se zyada gap ho sakta hai. Ye exact rolling 72-hour timer nahi hai.

IMPORTANT NOTES
- Script channel IDs ko automatically rename ya fuzzy-match nahi karti. XMLTV ke original IDs preserve hote hain; apni M3U me matching tvg-id manually set karna hoga.
- Agar do providers me same channel ID ho, to source order me pehla provider us ID ka owner hota hai. Isse same ID ke conflicting schedules ko mix hone se bachaya jata hai.
- Source priority: JioTV, Tata Play, Airtel Xstream, DishTV, ZEE5.
- 7 din ka matlab build ke current UTC time se agle 7 din; purane expired programmes hata diye jaate hain.
- Koi paid database, Cloudflare, PHP hosting ya secret key nahi chahiye.
- Public repository aur public Pages URL par EPG sabko accessible hoga.
- Public feed availability/format badalne par workflow fail ho sakta hai; Actions tab me error dikhega. Script empty/incomplete provider feed par naya deployment rok deti hai.

LICENSE / SOURCE
This project uses public XMLTV feed URLs from DebugDyno/epg-guides. Respect each upstream repository's terms and availability. This merger script is newly written for this repository and does not copy Tempest PHP project code.
