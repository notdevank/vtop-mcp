"""VTOP's own menu, as published in /vtop/content.

Extracted 2026-12-03 from the `data-url` attribute on every menu anchor.
This is the portal's authoritative feature list: 116 routes in 9 groups.
Regenerate after a VTOP upgrade with scripts/extract_menu.py.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MenuItem:
    route: str
    label: str
    group: str

    @property
    def path(self) -> str:
        return "/vtop/" + self.route


MENU: tuple[MenuItem, ...] = (
    MenuItem('academics/common/Curriculum', 'My Curriculum', 'Academics'),
    MenuItem('hrms/viewHodDeanDetails', 'HOD and Dean Info', 'Academics'),
    MenuItem('hrms/employeeSearchForStudent', 'Faculty Info', 'Academics'),
    MenuItem('academics/common/BiometricInfo', 'Biometric Info', 'Academics'),
    MenuItem('academics/common/StudentClassMessage', 'Class Messages', 'Academics'),
    MenuItem('academics/council/CouncilRegulationView/new', 'Regulation', 'Academics'),
    MenuItem('academics/additionalLearning/AdditionalLearningStudentView', 'Minor/ Honour', 'Academics'),
    MenuItem('academics/common/StudentTimeTable', 'Time Table', 'Academics'),
    MenuItem('academics/common/StudentAttendance', 'Class Attendance', 'Academics'),
    MenuItem('academics/common/CoursePageConsolidated', 'Course Page Consolidated', 'Academics'),
    MenuItem('examinations/StudentDA', 'Digital Assignment Upload', 'Academics'),
    MenuItem('academics/common/QCMStudentLogin', 'QCM View', 'Academics'),
    MenuItem('outcome/set/studentRegistrationPage', 'Outcome SET Conference', 'Academics'),
    MenuItem('academics/common/ExtraCurricular', 'Co-Extra Curricular', 'Academics'),
    MenuItem('academics/common/CalendarPreview', 'Academics Calendar', 'Academics'),
    MenuItem('academics/common/StudentRegistrationScheduleAllocation', 'Course Registration Allocation', 'Academics'),
    MenuItem('academics/student/PJTReg/loadRegistrationPage', 'Project Course', 'Academics'),
    MenuItem('academics/PJTReg/loadMultidisciplinaryMarkViewPage', 'Project Mark View', 'Academics'),
    MenuItem('apaarid/upload', 'Apaar ID Upload', 'Academics'),
    MenuItem('admissions/doGetPassedOutInformation', 'Graduated information', 'Academics'),
    MenuItem('pat/cdcTrainingReg/initial', 'CDC Wishlist', 'Academics'),
    MenuItem('proctor/viewProctorDetails', 'Proctor Details', 'Academics'),
    MenuItem('proctor/viewMessagesSendByProctor', 'Proctor Message', 'Academics'),
    MenuItem('academics/registration/wishlistRegPage', 'WishList', 'Academics'),
    MenuItem('academics/withdraw/courseWithdraw', 'Course Withdraw', 'Academics'),
    MenuItem('academics/exc/studentRegistration', 'EXC Registration', 'Academics'),
    MenuItem('academics/mooc/studentRegistration', 'MOOC Registration', 'Academics'),
    MenuItem('internship/InternshipRegistration', 'Industrial Internship', 'Academics'),
    MenuItem('academics/common/ProjectView', 'Project', 'Academics'),
    MenuItem('set/setRegistrationViewPage', 'SET Conference Registration', 'Academics'),
    MenuItem('academics/common/studentAllocationView', 'Registration Schedule', 'Academics'),
    MenuItem('fpp/studentProposal', 'Faculty Open Project', 'Academics'),
    MenuItem('examinations/StudExamSchedule', 'Exam Schedule', 'Examinations'),
    MenuItem('examinations/StudentMarkView', 'Marks', 'Examinations'),
    MenuItem('examinations/examGradeView/StudentGradeView', 'Grades', 'Examinations'),
    MenuItem('examinations/paperSeeing/PaperSeeing', 'Regular Paper See/Rev', 'Examinations'),
    MenuItem('examinations/examGradeView/StudentGradeHistory', 'Grade History', 'Examinations'),
    MenuItem('examinations/doGetAddLearnCourseDashboard', 'Additional Learning', 'Examinations'),
    MenuItem('examinations/gotToMoocCourseInitial', 'MOOC File upload', 'Examinations'),
    MenuItem('examinations/projectFileUpload/ProjectView', 'Project File Upload', 'Examinations'),
    MenuItem('examinations/ecaUpload/viewCourse', 'ECA File Upload', 'Examinations'),
    MenuItem('compre/eptScheduleShow', 'EPT schedule', 'Examinations'),
    MenuItem('examinations/reFAT/StudentReFATRequestPageController', 'Re-Exam Application', 'Examinations'),
    MenuItem('examinations/malpracticePunishmentDetails', 'Code of Conduct', 'Examinations'),
    MenuItem('examinations/arrearRegistration/RegularArrearStudentReg', 'Registration', 'Examinations'),
    MenuItem('examinations/arrearRegistration/LoadRegularArrearViewPage', 'Registration Details', 'Examinations'),
    MenuItem('examinations/arrearRegistration/viewRARExamSchedule', 'Exam Schedule', 'Examinations'),
    MenuItem('examinations/arrearRegistration/StudentArrearGradeView', 'Grade View', 'Examinations'),
    MenuItem('examinations/regularArrear/RegularArrearPaperSeeing', 'Paper See/Rev', 'Examinations'),
    MenuItem('compre/registrationForm', 'Comprehensive Exam', 'Examinations'),
    MenuItem('compre/questionPreview', 'Question Preview', 'Examinations'),
    MenuItem('compre/studentExamInfo', 'Exam Information', 'Examinations'),
    MenuItem('examinations/arrearRegistration/makeUpExam/makeupExamStudentReg', 'Registration', 'Examinations'),
    MenuItem('examinations/StudExamScheduleForMakeupExam', 'ME Exam Schedule', 'Examinations'),
    MenuItem('admissions/students/certificatesupload', 'Freshers Certificate Upload', 'Admissions'),
    MenuItem('finance/Payments', 'Payments', 'Finance'),
    MenuItem('finance/getStudentWalletUpload', 'Wallet Amount Add', 'Finance'),
    MenuItem('finance/getStudentReceipts', 'Payment Receipts', 'Finance'),
    MenuItem('finance/getStudentFeesIntimation', 'Fees Intimation', 'Finance'),
    MenuItem('finance/getOnlineTransfer', 'Online Transfer', 'Finance'),
    MenuItem('finance/libraryPayments', 'Library Due', 'Finance'),
    MenuItem('finance/refundRequest/raiseStudent', 'Refund Request - Student', 'Finance'),
    MenuItem('events/sixsigma/loadStudentViewPage', 'SixSigma Certificate', 'Events'),
    MenuItem('events/swf/certificateDownload', 'Certificate Download', 'Events'),
    MenuItem('event/uday/certificates', 'eCertificates', 'Events'),
    MenuItem('convocation/entryPage', 'Registration', 'Events'),
    MenuItem('event/swf/student/loadClubChapterEnrollmentPage', 'Club/Chapter Enrollment', 'Events'),
    MenuItem('event/swf/loadRequisitionPage', 'Event Requisition', 'Events'),
    MenuItem('event/swf/loadEventAttendance', 'Event Attendance', 'Events'),
    MenuItem('event/swf/loadEventRegistration', 'Event Registration', 'Events'),
    MenuItem('events/riviera/loadProposalForm', 'Event Proposal Form', 'Events'),
    MenuItem('events/gravitas/loadProposalForm', 'Gravitas Proposal Form', 'Events'),
    MenuItem('events/gravitas/student/viewCertificateDetails', 'graVITas Certificate', 'Events'),
    MenuItem('sap/SapManage', 'SAP Project', 'SAP/IR'),
    MenuItem('sap/SapCreditManage', 'Apply Credit Transfer', 'SAP/IR'),
    MenuItem('ir/student/inboundVisitingRequest', 'Student Inbound Request', 'SAP/IR'),
    MenuItem('ir/student/visitingRequest', 'Student Outbound Request', 'SAP/IR'),
    MenuItem('phyedu/facilityAvailable', 'Facility Registration', 'Services'),
    MenuItem('transport/transportRegistration', 'Transport Registration', 'Services'),
    MenuItem('pat/PatRegistrationProcess', 'PAT Registration', 'Services'),
    MenuItem('alumni/alumniTranscriptPageControl', 'Transcript Request', 'Services'),
    MenuItem('pat/NonCdcIntership', 'Non - CDC Internship Form', 'Services'),
    MenuItem('admissions/scholarshipPageController', 'Financial Assistance Scholarship', 'Services'),
    MenuItem('admissions/SpecialAchieversAwards', 'Achievements', 'Services'),
    MenuItem('admissions/programmeMigration', 'Programme Migration', 'Services'),
    MenuItem('hostels/late/hour/student/request/1', 'Late Hour Request', 'Services'),
    MenuItem('vitaa/finalyearcheck', 'Final Year Registration', 'Services'),
    MenuItem('admissions/reserachFresherCertUpload', 'Certificate Upload', 'Services'),
    MenuItem('others/esanad/doApply', 'eSanad Request', 'Services'),
    MenuItem('studentsRecord/StudentProfileAllView', 'Profile', 'Services'),
    MenuItem('proctor/viewStudentCredentials', 'Credentials', 'Services'),
    MenuItem('admissions/dayboarderForMenu', 'Dayboarder Info', 'Services'),
    MenuItem('admissions/AcknowledgmentView', 'Acknowledgement View', 'Services'),
    MenuItem('studentBankInformation/BankInfoStudent', 'Student Bank Info', 'Services'),
    MenuItem('admissions/getStudentScholarshipDetails', 'My Scholarships', 'Services'),
    MenuItem('backupCode/getBackupcodes', 'Backup Codes', 'Services'),
    MenuItem('controlpanel/ChangePassword', 'Change Password', 'Services'),
    MenuItem('controlpanel/ChangePreferredUser', 'Update LoginID', 'Services'),
    MenuItem('others/bonafide/StudentBonafidePageControl', 'Apply Bonafide', 'Services'),
    MenuItem('others/bonafide/StudentScholarshipController', 'Apply Scholarship', 'Services'),
    MenuItem('hrms/onlineBookRecommendation', 'Online Book Recommendation', 'Services'),
    MenuItem('get/healthcenter/feedback/questions', 'Health Center Feedback', 'Services'),
    MenuItem('academics/common/FaqPreview', 'FAQ', 'Services'),
    MenuItem('admissions/costCentreCircularsViewPageController', 'General', 'Services'),
    MenuItem('hostels/online/room/allotment/open', 'Online Booking - Summer', 'Hostels'),
    MenuItem('hostels/student/leave/1', 'Leave Request', 'Hostels'),
    MenuItem('hostels/vacating', 'Hostel Vacating', 'Hostels'),
    MenuItem('hostels/onlineMessChange', 'Mess Change', 'Hostels'),
    MenuItem('hostels/summerRoomDetails', 'Summer Room-Details', 'Hostels'),
    MenuItem('hostels/messComplaintPage', 'Mess Complaint', 'Hostels'),
    MenuItem('hostels/hostelBonafide', 'Hostel Bonafide', 'Hostels'),
    MenuItem('hostels/counsellingSlotTimings', 'Know Your Rank', 'Hostels'),
    MenuItem('hostels/counselling/provisional/order/1', 'Provisional Allotment Letter', 'Hostels'),
    MenuItem('hostels/counselling/mess/registration', 'Mess Selection 2026-2027', 'Hostels'),
    MenuItem('others/genericfeedback/initViewGenericFeedback', 'Feedback Form', 'Feedback'),
    MenuItem('academics/common/StudentClassGrievance', 'Course Feedback 24x7', 'Feedback'),)

BY_ROUTE: dict[str, MenuItem] = {item.route: item for item in MENU}


def lookup(name: str) -> MenuItem:
    """Resolve a route or a menu label (case-insensitive)."""
    if name in BY_ROUTE:
        return BY_ROUTE[name]
    lowered = name.lower()
    for item in MENU:
        if item.label.lower() == lowered or item.route.lower() == lowered:
            return item
    matches = [item for item in MENU if lowered in item.label.lower() or lowered in item.route.lower()]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise KeyError(f"No menu item matches {name!r}.")
    options = ", ".join(f"{item.label} ({item.route})" for item in matches[:6])
    raise KeyError(f"{name!r} is ambiguous: {options}")


def by_group() -> dict[str, list[MenuItem]]:
    grouped: dict[str, list[MenuItem]] = {}
    for item in MENU:
        grouped.setdefault(item.group, []).append(item)
    return grouped
