# Coverage: VTOP's 116 menu screens

Extracted from the `data-url` attribute of every menu anchor in `/vtop/content`.
Every route is reachable through `vtop screen <route>` or the `read_screen` MCP
tool; the `typed` rows additionally have a purpose-built parser and command.

| status | screens | how |
| --- | ---: | --- |
| typed | 10 | dedicated command + parser |
| generic | 18 | `vtop screen` returns tables and details |
| form | 19 | page renders a form; data appears after a choice |
| action+form | 13 | writing flows — readable; only the mess complaint has a typed write |
| static | 51 | informational page, text only |
| n/a | 5 | portal reports nothing for this account |
| **total** | **116** | |

## Every screen

| group | screen | route | status | how |
| --- | --- | --- | --- | --- |
| Academics | My Curriculum | `academics/common/Curriculum` | static | `vtop screen` (text only) |
| Academics | HOD and Dean Info | `hrms/viewHodDeanDetails` | generic | `vtop screen` · 2 table(s), 8 row(s) |
| Academics | Faculty Info | `hrms/employeeSearchForStudent` | static | `vtop screen` (text only) |
| Academics | Biometric Info | `academics/common/BiometricInfo` | static | `vtop screen` (text only) |
| Academics | Class Messages | `academics/common/StudentClassMessage` | static | `vtop screen` (text only) |
| Academics | Regulation | `academics/council/CouncilRegulationView/new` | static | `vtop screen` (text only) |
| Academics | Minor/ Honour | `academics/additionalLearning/AdditionalLearningStudentView` | form | `vtop screen` (form only until a parameter is chosen) |
| Academics | Time Table | `academics/common/StudentTimeTable` | typed | `vtop timetable` · `week` · `today` |
| Academics | Class Attendance | `academics/common/StudentAttendance` | typed | `vtop attendance` |
| Academics | Course Page Consolidated | `academics/common/CoursePageConsolidated` | form | `vtop screen` (form only until a parameter is chosen) |
| Academics | Digital Assignment Upload | `examinations/StudentDA` | action+form | read via `vtop screen`, writes out of scope |
| Academics | QCM View | `academics/common/QCMStudentLogin` | form | `vtop screen` (form only until a parameter is chosen) |
| Academics | Outcome SET Conference | `outcome/set/studentRegistrationPage` | static | `vtop screen` (text only) |
| Academics | Co-Extra Curricular | `academics/common/ExtraCurricular` | form | `vtop screen` (form only until a parameter is chosen) |
| Academics | Academics Calendar | `academics/common/CalendarPreview` | form | `vtop screen` (form only until a parameter is chosen) |
| Academics | Course Registration Allocation | `academics/common/StudentRegistrationScheduleAllocation` | static | `vtop screen` (text only) |
| Academics | Project Course | `academics/student/PJTReg/loadRegistrationPage` | static | `vtop screen` (text only) |
| Academics | Project Mark View | `academics/PJTReg/loadMultidisciplinaryMarkViewPage` | form | `vtop screen` (form only until a parameter is chosen) |
| Academics | Apaar ID Upload | `apaarid/upload` | static | `vtop screen` (text only) |
| Academics | Graduated information | `admissions/doGetPassedOutInformation` | static | `vtop screen` (text only) |
| Academics | CDC Wishlist | `pat/cdcTrainingReg/initial` | n/a | portal reports nothing for this account |
| Academics | Proctor Details | `proctor/viewProctorDetails` | generic | `vtop screen` · 1 table(s), 9 row(s) |
| Academics | Proctor Message | `proctor/viewMessagesSendByProctor` | typed | `vtop proctor` |
| Academics | WishList | `academics/registration/wishlistRegPage` | action+form | read via `vtop screen`, writes out of scope |
| Academics | Course Withdraw | `academics/withdraw/courseWithdraw` | static | `vtop screen` (text only) |
| Academics | EXC Registration | `academics/exc/studentRegistration` | static | `vtop screen` (text only) |
| Academics | MOOC Registration | `academics/mooc/studentRegistration` | static | `vtop screen` (text only) |
| Academics | Industrial Internship | `internship/InternshipRegistration` | static | `vtop screen` (text only) |
| Academics | Project | `academics/common/ProjectView` | form | `vtop screen` (form only until a parameter is chosen) |
| Academics | SET Conference Registration | `set/setRegistrationViewPage` | action+form | read via `vtop screen`, writes out of scope |
| Academics | Registration Schedule | `academics/common/studentAllocationView` | static | `vtop screen` (text only) |
| Academics | Faculty Open Project | `fpp/studentProposal` | generic | `vtop screen` · 2 table(s), 293 row(s) |
| Examinations | Exam Schedule | `examinations/StudExamSchedule` | typed | `vtop exams` |
| Examinations | Marks | `examinations/StudentMarkView` | typed | `vtop marks` |
| Examinations | Grades | `examinations/examGradeView/StudentGradeView` | form | `vtop screen` (form only until a parameter is chosen) |
| Examinations | Regular Paper See/Rev | `examinations/paperSeeing/PaperSeeing` | form | `vtop screen` (form only until a parameter is chosen) |
| Examinations | Grade History | `examinations/examGradeView/StudentGradeHistory` | typed | `vtop grades` |
| Examinations | Additional Learning | `examinations/doGetAddLearnCourseDashboard` | form | `vtop screen` (form only until a parameter is chosen) |
| Examinations | MOOC File upload | `examinations/gotToMoocCourseInitial` | action+form | read via `vtop screen`, writes out of scope |
| Examinations | Project File Upload | `examinations/projectFileUpload/ProjectView` | action+form | read via `vtop screen`, writes out of scope |
| Examinations | ECA File Upload | `examinations/ecaUpload/viewCourse` | action+form | read via `vtop screen`, writes out of scope |
| Examinations | EPT schedule | `compre/eptScheduleShow` | n/a | portal reports nothing for this account |
| Examinations | Re-Exam Application | `examinations/reFAT/StudentReFATRequestPageController` | action+form | read via `vtop screen`, writes out of scope |
| Examinations | Code of Conduct | `examinations/malpracticePunishmentDetails` | generic | `vtop screen` · 2 table(s), 32 row(s) |
| Examinations | Registration | `examinations/arrearRegistration/RegularArrearStudentReg` | static | `vtop screen` (text only) |
| Examinations | Registration Details | `examinations/arrearRegistration/LoadRegularArrearViewPage` | action+form | read via `vtop screen`, writes out of scope |
| Examinations | Exam Schedule | `examinations/arrearRegistration/viewRARExamSchedule` | static | `vtop screen` (text only) |
| Examinations | Grade View | `examinations/arrearRegistration/StudentArrearGradeView` | action+form | read via `vtop screen`, writes out of scope |
| Examinations | Paper See/Rev | `examinations/regularArrear/RegularArrearPaperSeeing` | form | `vtop screen` (form only until a parameter is chosen) |
| Examinations | Comprehensive Exam | `compre/registrationForm` | static | `vtop screen` (text only) |
| Examinations | Question Preview | `compre/questionPreview` | generic | `vtop screen` · 14 table(s), 1053 row(s) |
| Examinations | Exam Information | `compre/studentExamInfo` | static | `vtop screen` (text only) |
| Examinations | Registration | `examinations/arrearRegistration/makeUpExam/makeupExamStudentReg` | generic | `vtop screen` · 2 table(s), 2 row(s) |
| Examinations | ME Exam Schedule | `examinations/StudExamScheduleForMakeupExam` | form | `vtop screen` (form only until a parameter is chosen) |
| Admissions | Freshers Certificate Upload | `admissions/students/certificatesupload` | static | `vtop screen` (text only) |
| Finance | Payments | `finance/Payments` | generic | `vtop screen` · 2 table(s), 2 row(s) |
| Finance | Wallet Amount Add | `finance/getStudentWalletUpload` | static | `vtop screen` (text only) |
| Finance | Payment Receipts | `finance/getStudentReceipts` | typed | `vtop fees` |
| Finance | Fees Intimation | `finance/getStudentFeesIntimation` | generic | `vtop screen` · 1 table(s), 1 row(s) |
| Finance | Online Transfer | `finance/getOnlineTransfer` | typed | `vtop transfers` |
| Finance | Library Due | `finance/libraryPayments` | typed | `vtop library` |
| Finance | Refund Request - Student | `finance/refundRequest/raiseStudent` | static | `vtop screen` (text only) |
| Events | SixSigma Certificate | `events/sixsigma/loadStudentViewPage` | static | `vtop screen` (text only) |
| Events | Certificate Download | `events/swf/certificateDownload` | static | `vtop screen` (text only) |
| Events | eCertificates | `event/uday/certificates` | generic | `vtop screen` · 1 table(s), 2 row(s) |
| Events | Registration | `convocation/entryPage` | static | `vtop screen` (text only) |
| Events | Club/Chapter Enrollment | `event/swf/student/loadClubChapterEnrollmentPage` | generic | `vtop screen` · 2 table(s), 172 row(s) |
| Events | Event Requisition | `event/swf/loadRequisitionPage` | static | `vtop screen` (text only) |
| Events | Event Attendance | `event/swf/loadEventAttendance` | static | `vtop screen` (text only) |
| Events | Event Registration | `event/swf/loadEventRegistration` | generic | `vtop screen` · 2 table(s), 19 row(s) |
| Events | Event Proposal Form | `events/riviera/loadProposalForm` | static | `vtop screen` (text only) |
| Events | Gravitas Proposal Form | `events/gravitas/loadProposalForm` | static | `vtop screen` (text only) |
| Events | graVITas Certificate | `events/gravitas/student/viewCertificateDetails` | static | `vtop screen` (text only) |
| SAP/IR | SAP Project | `sap/SapManage` | generic | `vtop screen` · 1 table(s), 1 row(s) |
| SAP/IR | Apply Credit Transfer | `sap/SapCreditManage` | static | `vtop screen` (text only) |
| SAP/IR | Student Inbound Request | `ir/student/inboundVisitingRequest` | action+form | read via `vtop screen`, writes out of scope |
| SAP/IR | Student Outbound Request | `ir/student/visitingRequest` | action+form | read via `vtop screen`, writes out of scope |
| Services | Facility Registration | `phyedu/facilityAvailable` | generic | `vtop screen` · 1 table(s), 11 row(s) |
| Services | Transport Registration | `transport/transportRegistration` | action+form | read via `vtop screen`, writes out of scope |
| Services | PAT Registration | `pat/PatRegistrationProcess` | n/a | portal reports nothing for this account |
| Services | Transcript Request | `alumni/alumniTranscriptPageControl` | static | `vtop screen` (text only) |
| Services | Non - CDC Internship Form | `pat/NonCdcIntership` | static | `vtop screen` (text only) |
| Services | Financial Assistance Scholarship | `admissions/scholarshipPageController` | static | `vtop screen` (text only) |
| Services | Achievements | `admissions/SpecialAchieversAwards` | form | `vtop screen` (form only until a parameter is chosen) |
| Services | Programme Migration | `admissions/programmeMigration` | static | `vtop screen` (text only) |
| Services | Late Hour Request | `hostels/late/hour/student/request/1` | static | `vtop screen` (text only) |
| Services | Final Year Registration | `vitaa/finalyearcheck` | static | `vtop screen` (text only) |
| Services | Certificate Upload | `admissions/reserachFresherCertUpload` | static | `vtop screen` (text only) |
| Services | eSanad Request | `others/esanad/doApply` | n/a | portal reports nothing for this account |
| Services | Profile | `studentsRecord/StudentProfileAllView` | typed | `vtop profile` |
| Services | Credentials | `proctor/viewStudentCredentials` | generic | `vtop screen` · 2 table(s), 4 row(s) |
| Services | Dayboarder Info | `admissions/dayboarderForMenu` | static | `vtop screen` (text only) |
| Services | Acknowledgement View | `admissions/AcknowledgmentView` | static | `vtop screen` (text only) |
| Services | Student Bank Info | `studentBankInformation/BankInfoStudent` | form | `vtop screen` (form only until a parameter is chosen) |
| Services | My Scholarships | `admissions/getStudentScholarshipDetails` | form | `vtop screen` (form only until a parameter is chosen) |
| Services | Backup Codes | `backupCode/getBackupcodes` | static | `vtop screen` (text only) |
| Services | Change Password | `controlpanel/ChangePassword` | static | `vtop screen` (text only) |
| Services | Update LoginID | `controlpanel/ChangePreferredUser` | generic | `vtop screen` · 1 table(s), 5 row(s) |
| Services | Apply Bonafide | `others/bonafide/StudentBonafidePageControl` | action+form | read via `vtop screen`, writes out of scope |
| Services | Apply Scholarship | `others/bonafide/StudentScholarshipController` | generic | `vtop screen` · 1 table(s), 1 row(s) |
| Services | Online Book Recommendation | `hrms/onlineBookRecommendation` | static | `vtop screen` (text only) |
| Services | Health Center Feedback | `get/healthcenter/feedback/questions` | static | `vtop screen` (text only) |
| Services | FAQ | `academics/common/FaqPreview` | form | `vtop screen` (form only until a parameter is chosen) |
| Services | General | `admissions/costCentreCircularsViewPageController` | static | `vtop screen` (text only) |
| Hostels | Online Booking - Summer | `hostels/online/room/allotment/open` | static | `vtop screen` (text only) |
| Hostels | Leave Request | `hostels/student/leave/1` | static | `vtop screen` (text only) |
| Hostels | Hostel Vacating | `hostels/vacating` | form | `vtop screen` (form only until a parameter is chosen) |
| Hostels | Mess Change | `hostels/onlineMessChange` | static | `vtop screen` (text only) |
| Hostels | Summer Room-Details | `hostels/summerRoomDetails` | n/a | portal reports nothing for this account |
| Hostels | Mess Complaint | `hostels/messComplaintPage` | typed write | `vtop complaint --confirm` |
| Hostels | Hostel Bonafide | `hostels/hostelBonafide` | form | `vtop screen` (form only until a parameter is chosen) |
| Hostels | Know Your Rank | `hostels/counsellingSlotTimings` | generic | `vtop screen` · 1 table(s), 6 row(s) |
| Hostels | Provisional Allotment Letter | `hostels/counselling/provisional/order/1` | static | `vtop screen` (text only) |
| Hostels | Mess Selection 2026-2027 | `hostels/counselling/mess/registration` | static | `vtop screen` (text only) |
| Feedback | Feedback Form | `others/genericfeedback/initViewGenericFeedback` | generic | `vtop screen` · 1 table(s), 13 row(s) |
| Feedback | Course Feedback 24x7 | `academics/common/StudentClassGrievance` | form | `vtop screen` (form only until a parameter is chosen) |
