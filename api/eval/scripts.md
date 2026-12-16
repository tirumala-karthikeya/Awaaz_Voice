# Scripts to read aloud for the accuracy test

DRAFT translations: please have a native speaker fix anything that sounds unnatural *before* recording,
then update the `reference` column in the manifest to match exactly what was read.

Record each script 3-5 times with different volunteers (phone, normal room, some background noise is good).
Also record 10-15 *unscripted* reports per language and have a person type what was said into `reference`.

## kn_crp_visit_01.webm  (kn, template `step_crp_visit`)

> ಇಂದು ನಾನು ಶಾಲೆಗೆ ಭೇಟಿ ನೀಡಿದೆ. ಮೂರು ತರಗತಿಗಳನ್ನು ವೀಕ್ಷಿಸಿದೆ. ಬೋಧನೆಗೆ ನಾಲ್ಕರಲ್ಲಿ ಮೂರು ಅಂಕ ಕೊಡುತ್ತೇನೆ. ಮುಖ್ಯ ಶಿಕ್ಷಕರೊಂದಿಗೆ ಚರ್ಚೆ ಮಾಡಿದೆ, ಪ್ರತಿದಿನ ಓದುವ ಅವಧಿ ಆರಂಭಿಸಲು ಒಪ್ಪಿಕೊಂಡೆವು.

English meaning: Today I visited the school. I observed three classes. I give the teaching 3 out of 4. I discussed with the head teacher; we agreed to start a daily reading period.

Expected fields: `{"classrooms_observed": 3, "observation_score": 3, "hm_discussion_done": true, "action_points": "daily reading period"}`

## kn_mip_01.webm  (kn, template `mip_progress_update`)

> ನಮ್ಮ ಓದುವ ಮೂಲೆ ಯೋಜನೆ ನಡೆಯುತ್ತಿದೆ. ಸುಮಾರು ಅರವತ್ತು ಶೇಕಡಾ ಕಾರ್ಯಗಳು ಮುಗಿದಿವೆ. ಈ ವಾರ ಪೋಷಕರ ಸಭೆ ನಡೆಸಿದೆವು. ಪುಸ್ತಕಗಳು ಇನ್ನೂ ಬಂದಿಲ್ಲ.

English meaning: Our reading corner project is in progress. About sixty percent of tasks are done. We held a parents' meeting this week. The books have not arrived yet.

Expected fields: `{"project": "reading_corner", "status": "in_progress", "percent_complete": 60, "task_done": "parents meeting", "blocker": "books not arrived"}`

## kn_stem_01.webm  (kn, template `step_stem_lab_log`)

> ಇಂದು ಏಳನೇ ತರಗತಿಗೆ ಸರಳ ವಿದ್ಯುತ್ ಮಂಡಲ ಚಟುವಟಿಕೆ ಮಾಡಿದೆವು. ಮೂವತ್ತೆರಡು ವಿದ್ಯಾರ್ಥಿಗಳು ಭಾಗವಹಿಸಿದರು. ಬ್ಯಾಟರಿಗಳು ಚಾರ್ಜ್ ಆಗಿರಲಿಲ್ಲ.

English meaning: Today grade 7 did a simple electric circuit activity. Thirty-two students took part. The batteries were not charged.

Expected fields: `{"grade": 7, "activity": "simple circuit", "students_present": 32, "equipment_working": false, "equipment_issue": "batteries not charged"}`

## hi_brp_visit_01.webm  (hi, template `pbl_brp_visit`)

> आज मैंने कक्षा सात का विज्ञान का PBL सत्र देखा। बच्चे पानी साफ़ करने वाला फ़िल्टर बना रहे थे। कक्षा में इकतालीस बच्चे नामांकित हैं और चौंतीस उपस्थित थे। मैं इस सत्र को चार में से तीन अंक दूँगा। सामग्री कम थी, चार्ट पेपर नहीं था।

English meaning: Today I saw a grade 7 science PBL session. Students were building a water filter. 41 enrolled, 34 present. I'd give the session 3 out of 4. Materials were short - no chart paper.

Expected fields: `{"grade": 7, "subject": "science", "session_observed": true, "observation_score": 3, "students_enrolled": 41, "students_present": 34, "materials_available": false, "materials_missing": "chart paper"}`

## hi_session_01.webm  (hi, template `pbl_session_log`)

> आज कक्षा छह में गणित का प्रोजेक्ट हुआ, बाज़ार भाव ट्रैकर। अभी हम खोज वाले चरण में हैं। अड़तीस में से तीस बच्चों ने भाग लिया।

English meaning: Today grade 6 did a maths project, the market price tracker. We are in the investigation stage. Thirty of thirty-eight students took part.

Expected fields: `{"grade": 6, "subject": "maths", "project_title": "market price tracker", "stage": "investigation", "students_enrolled": 38, "students_present": 30}`

## hi_mip_01.webm  (hi, template `mip_progress_update`)

> हमारा बच्चों की उपस्थिति वाला प्रोजेक्ट शुरू हो गया है, लगभग बीस प्रतिशत काम हुआ है। हमने शुरुआती आंकड़े इकट्ठा कर लिए हैं।

English meaning: Our student attendance project has started; about twenty percent is done. We have collected the baseline data.

Expected fields: `{"project": "student_attendance", "status": "started", "percent_complete": 20, "task_done": "baseline data"}`

## en_brp_visit_01.webm  (en, template `pbl_brp_visit`)

> Visited the school today and saw grade 8 maths. The PBL session was running, I'd give it a 2. Forty-five enrolled, thirty-nine present. Materials were fine. They need teacher training.

Expected fields: `{"grade": 8, "subject": "maths", "session_observed": true, "observation_score": 2, "students_enrolled": 45, "students_present": 39, "materials_available": true, "support_needed": ["teacher_training"]}`

## te_crp_visit_01.webm  (te, template `step_crp_visit`)

> ఈ రోజు నేను పాఠశాలను సందర్శించాను. రెండు తరగతులు చూశాను. బోధనకు నాలుగులో మూడు స్కోరు ఇస్తాను. ప్రధానోపాధ్యాయులతో చర్చించాను, ప్రతి రోజూ చదువు సమయం మొదలుపెట్టాలని అంగీకరించాం.

English meaning: Today I visited the school. I observed two classes. I give the teaching 3 out of 4. I discussed with the head teacher; we agreed to start a daily reading time.

Expected fields: `{"classrooms_observed": 2, "observation_score": 3, "hm_discussion_done": true, "action_points": "daily reading time"}`

## te_stem_01.webm  (te, template `step_stem_lab_log`)

> ఈ రోజు ఎనిమిదో తరగతికి అయస్కాంతాల కార్యకలాపం చేశాం. ఇరవై ఎనిమిది మంది విద్యార్థులు పాల్గొన్నారు. మైక్రోస్కోప్ పనిచేయలేదు.

English meaning: Today we did a magnets activity with grade 8. Twenty-eight students took part. The microscope was not working.

Expected fields: `{"grade": 8, "activity": "magnets", "students_present": 28, "equipment_working": false, "equipment_issue": "microscope not working"}`

## te_mip_01.webm  (te, template `mip_progress_update`)

> మా గ్రంథాలయ ప్రాజెక్ట్ జరుగుతోంది. దాదాపు నలభై శాతం పనులు పూర్తయ్యాయి. ఈ వారం పుస్తకాల జాబితా తయారు చేశాం. అల్మారాలు ఇంకా రాలేదు.

English meaning: Our library project is in progress. About forty percent of the tasks are done. This week we made the book list. The shelves have not come yet.

Expected fields: `{"project": "library_activation", "status": "in_progress", "percent_complete": 40, "task_done": "book list", "blocker": "shelves not arrived"}`
