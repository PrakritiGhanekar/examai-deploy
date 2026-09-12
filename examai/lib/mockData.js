/**
 * Mock data for the Milestone 2 screens.
 *
 * Shaped to match the API responses exactly — the same field names the
 * schemas produce — so a screen built against this renders unchanged when the
 * fetch is swapped in. Anything the mock invents that the server does not
 * return is a screen that will break the day it is wired up.
 *
 * The numbers are deliberately untidy. A demo where every AI suggestion is
 * accepted and every suspicion score is zero shows nothing about how the
 * system behaves; these include a disputed mark, an unreadable scan, a
 * low-confidence suggestion and a genuinely flagged sitting, because those
 * are the cases the screens exist to handle.
 */

// --- GET /dashboard/examiner ------------------------------------------------

export const EXAMINER_OVERVIEW = {
  active_exams: 4,
  live_sessions: 27,
  students_enrolled: 214,
  flagged_sessions: 6,
  pending_reviews: 38,
  awaiting_publication: 12,
  papers_marked_today: 96,
  mean_score_percent: 68.4,
};

// --- GET /dashboard/examiner/exams -----------------------------------------

export const EXAM_SUMMARIES = [
  {
    exam_id: 41,
    title: "Data Structures — Mid-term",
    subject: "Computer Science",
    duration_minutes: 90,
    question_count: 20,
    is_published: true,
    scheduled_start: "2026-09-12T09:30:00Z",
    scheduled_end: "2026-09-12T12:30:00Z",
    sessions_total: 64,
    sessions_in_progress: 27,
    sessions_submitted: 37,
    pending_reviews: 22,
    flagged_sessions: 4,
    mean_score_percent: 71.2,
  },
  {
    exam_id: 38,
    title: "Computer Networks — Unit Test 2",
    subject: "Computer Science",
    duration_minutes: 60,
    question_count: 15,
    is_published: true,
    scheduled_start: "2026-09-10T14:00:00Z",
    scheduled_end: "2026-09-10T15:30:00Z",
    sessions_total: 58,
    sessions_in_progress: 0,
    sessions_submitted: 58,
    pending_reviews: 11,
    flagged_sessions: 2,
    mean_score_percent: 64.8,
  },
  {
    exam_id: 35,
    title: "Operating Systems — Quiz 3",
    subject: "Computer Science",
    duration_minutes: 30,
    question_count: 10,
    is_published: true,
    scheduled_start: "2026-09-08T11:00:00Z",
    scheduled_end: "2026-09-08T11:45:00Z",
    sessions_total: 61,
    sessions_in_progress: 0,
    sessions_submitted: 61,
    pending_reviews: 0,
    flagged_sessions: 0,
    mean_score_percent: 78.9,
  },
  {
    exam_id: 44,
    title: "Database Systems — End Semester",
    subject: "Computer Science",
    duration_minutes: 180,
    question_count: 20,
    is_published: false,
    scheduled_start: "2026-09-19T09:00:00Z",
    scheduled_end: "2026-09-19T12:30:00Z",
    sessions_total: 0,
    sessions_in_progress: 0,
    sessions_submitted: 0,
    pending_reviews: 0,
    flagged_sessions: 0,
    mean_score_percent: null,
  },
];

/** Ordered score bands for the distribution. Ordinal — the order is the point. */
export const SCORE_DISTRIBUTION = [
  { label: "0–34", count: 4 },
  { label: "35–49", count: 9 },
  { label: "50–64", count: 18 },
  { label: "65–79", count: 24 },
  { label: "80+", count: 12 },
];

// --- GET /grading/queue ----------------------------------------------------

export const GRADING_QUEUE = [
  {
    answer_id: 9041,
    session_id: 812,
    question_id: 214,
    student_id: 77,
    student_name: "Ritika Deshpande",
    exam_id: 41,
    exam_title: "Data Structures — Mid-term",
    question_type: "long_answer",
    prompt:
      "Explain why an AVL tree performs a rotation after insertion, and describe the difference between a single and a double rotation. Give the height condition that triggers each.",
    model_answer:
      "An insertion can make a subtree's balance factor exceed ±1. A rotation restores the height invariant so lookup stays O(log n). A single rotation fixes the left-left and right-right cases, where the inserted node is on the outside of the unbalanced subtree. A double rotation is needed for left-right and right-left, where an inner child must first be rotated outward before the outer rotation can apply.",
    key_concepts: [
      "balance factor exceeds ±1",
      "restores O(log n) height",
      "single rotation for outside cases",
      "double rotation for inside cases",
    ],
    max_marks: 8,
    text_answer:
      "After inserting a node the balance factor of some ancestor can become +2 or -2, which breaks the AVL invariant. A rotation is done to bring the height difference back to at most one so that searching stays logarithmic. If the new node was added on the outer side, a single rotation is enough. If it was added on the inner side then one rotation is not enough because it just moves the problem, so we do two rotations — first on the child, then on the node itself.",
    word_count: 91,
    image_answer_url: null,
    image_thumbnail_url: null,
    ocr_text: null,
    ocr_confidence: null,
    ocr_engine: null,
    ai_score: 6.5,
    ai_feedback:
      "Covered 3 of 4 key concepts. Explained both rotation cases correctly but never names the O(log n) bound explicitly, describing it only as 'logarithmic'.",
    ai_confidence: 0.78,
    ai_model: "gpt-4o",
    ai_concept_breakdown: {
      matched: ["balance factor exceeds ±1", "single rotation for outside cases", "double rotation for inside cases"],
      missed: ["restores O(log n) height"],
    },
    grading_status: "ai_suggested",
    review_reason: "subjective",
    final_score: null,
    examiner_comment: null,
    score_was_overridden: false,
    suspicion_score: 8,
  },
  {
    answer_id: 9042,
    session_id: 818,
    question_id: 219,
    student_id: 91,
    student_name: "Aman Qureshi",
    exam_id: 41,
    exam_title: "Data Structures — Mid-term",
    question_type: "image_upload",
    prompt:
      "Trace the insertion of the keys 30, 20, 10 into an initially empty AVL tree. Show the tree after each insertion and mark the rotation performed.",
    model_answer:
      "Inserting 30 then 20 keeps the tree balanced. Inserting 10 makes the root's balance factor +2 with the new node on the outer left, so a single right rotation about 30 gives root 20 with children 10 and 30.",
    key_concepts: ["balance factor +2 at root", "left-left case", "single right rotation", "final root is 20"],
    max_marks: 6,
    text_answer: null,
    image_answer_url: "/uploads/answers/s818_q219_demo.jpg",
    image_thumbnail_url: "/uploads/thumbs/s818_q219_demo.jpg",
    ocr_text:
      "insert 30 -> root 30. insert 20 -> 30 with left child 20, bf = 1 ok. insert 10 -> bf at 30 becomes 2, left left case, rotate right about 30. new root 20, children 10 and 30.",
    ocr_confidence: 0.71,
    ocr_engine: "tesseract",
    ai_score: 5.5,
    ai_feedback:
      "Transcript covers all four key points and the final tree is correct. Confidence is limited by handwriting quality — verify the tree diagrams against the original image.",
    ai_confidence: 0.62,
    ai_model: "gpt-4o",
    ai_concept_breakdown: {
      matched: ["balance factor +2 at root", "left-left case", "single right rotation", "final root is 20"],
      missed: [],
    },
    grading_status: "ai_suggested",
    review_reason: "handwritten",
    final_score: null,
    examiner_comment: null,
    score_was_overridden: false,
    suspicion_score: 12,
  },
  {
    answer_id: 9043,
    session_id: 806,
    question_id: 221,
    student_id: 63,
    student_name: "Sneha Iyer",
    exam_id: 41,
    exam_title: "Data Structures — Mid-term",
    question_type: "short_answer",
    prompt: "State the worst-case time complexity of search in an unbalanced binary search tree, and say why.",
    model_answer:
      "O(n), because an unbalanced tree can degenerate into a linked list when keys are inserted in sorted order, so a search may visit every node.",
    key_concepts: ["O(n) worst case", "degenerates to a linked list", "sorted insertion order"],
    max_marks: 3,
    text_answer: "It is O(n) since the tree can become like a list.",
    word_count: 11,
    image_answer_url: null,
    image_thumbnail_url: null,
    ocr_text: null,
    ocr_confidence: null,
    ocr_engine: null,
    ai_score: 2.0,
    ai_feedback:
      "Covered 2 of 3 key concepts. States the bound and the degenerate shape, but does not say what causes it — sorted insertion order is not mentioned.",
    ai_confidence: 0.84,
    ai_model: "gpt-4o",
    ai_concept_breakdown: {
      matched: ["O(n) worst case", "degenerates to a linked list"],
      missed: ["sorted insertion order"],
    },
    grading_status: "ai_suggested",
    review_reason: "subjective",
    final_score: null,
    examiner_comment: null,
    score_was_overridden: false,
    suspicion_score: 0,
  },
  {
    answer_id: 9044,
    session_id: 823,
    question_id: 219,
    student_id: 105,
    student_name: "Farhan Shaikh",
    exam_id: 41,
    exam_title: "Data Structures — Mid-term",
    question_type: "image_upload",
    prompt:
      "Trace the insertion of the keys 30, 20, 10 into an initially empty AVL tree. Show the tree after each insertion and mark the rotation performed.",
    model_answer:
      "Inserting 30 then 20 keeps the tree balanced. Inserting 10 makes the root's balance factor +2 with the new node on the outer left, so a single right rotation about 30 gives root 20 with children 10 and 30.",
    key_concepts: ["balance factor +2 at root", "left-left case", "single right rotation", "final root is 20"],
    max_marks: 6,
    text_answer: null,
    image_answer_url: "/uploads/answers/s823_q219_demo.jpg",
    image_thumbnail_url: "/uploads/thumbs/s823_q219_demo.jpg",
    // The case worth designing for: OCR came back with nothing usable, so
    // there is no suggestion at all and the examiner must open the image.
    ocr_text: null,
    ocr_confidence: 0.09,
    ocr_engine: "tesseract",
    ai_score: null,
    ai_feedback: null,
    ai_confidence: null,
    ai_model: null,
    ai_concept_breakdown: null,
    grading_status: "pending",
    review_reason: "ocr_failed",
    final_score: null,
    examiner_comment: null,
    score_was_overridden: false,
    suspicion_score: 22,
  },
  {
    answer_id: 9045,
    session_id: 831,
    question_id: 214,
    student_id: 118,
    student_name: "Kabir Malhotra",
    exam_id: 41,
    exam_title: "Data Structures — Mid-term",
    question_type: "long_answer",
    prompt:
      "Explain why an AVL tree performs a rotation after insertion, and describe the difference between a single and a double rotation. Give the height condition that triggers each.",
    model_answer:
      "An insertion can make a subtree's balance factor exceed ±1. A rotation restores the height invariant so lookup stays O(log n). A single rotation fixes the left-left and right-right cases, where the inserted node is on the outside of the unbalanced subtree. A double rotation is needed for left-right and right-left, where an inner child must first be rotated outward before the outer rotation can apply.",
    key_concepts: [
      "balance factor exceeds ±1",
      "restores O(log n) height",
      "single rotation for outside cases",
      "double rotation for inside cases",
    ],
    max_marks: 8,
    text_answer:
      "Rotations keep the tree balanced. There are four types: LL, RR, LR and RL. LL and RR need one rotation and LR and RL need two.",
    word_count: 29,
    image_answer_url: null,
    image_thumbnail_url: null,
    ocr_text: null,
    ocr_confidence: null,
    ocr_engine: null,
    ai_score: 3.0,
    ai_feedback:
      "Names the four cases and the rotation count for each, but gives no height condition and does not say what a rotation restores. Reads as recall rather than explanation.",
    // Below the 0.55 floor: bulk-accept will refuse this one.
    ai_confidence: 0.41,
    ai_model: "gpt-4o",
    ai_concept_breakdown: {
      matched: ["single rotation for outside cases", "double rotation for inside cases"],
      missed: ["balance factor exceeds ±1", "restores O(log n) height"],
    },
    grading_status: "ai_suggested",
    review_reason: "low_confidence",
    final_score: null,
    examiner_comment: null,
    score_was_overridden: false,
    suspicion_score: 5,
  },
  {
    answer_id: 9046,
    session_id: 809,
    question_id: 226,
    student_id: 84,
    student_name: "Meera Nambiar",
    exam_id: 41,
    exam_title: "Data Structures — Mid-term",
    question_type: "long_answer",
    prompt: "Compare hashing with balanced binary search trees for an ordered-range query workload.",
    model_answer:
      "A hash table gives O(1) point lookup but no ordering, so a range query degrades to a full scan. A balanced BST gives O(log n) lookup and supports ordered traversal, making range queries O(log n + k).",
    key_concepts: ["hash has no ordering", "range query needs a scan under hashing", "BST supports ordered traversal", "O(log n + k) range"],
    max_marks: 8,
    text_answer:
      "Hashing is faster for a single key because it is constant time while a tree is log n. But a hash table stores keys in bucket order which has nothing to do with key order, so to answer a range query you would have to look at every bucket. A balanced BST keeps keys in order so you can find the start of the range in log n and then walk forward, which is log n plus the number of results.",
    word_count: 79,
    image_answer_url: null,
    image_thumbnail_url: null,
    ocr_text: null,
    ocr_confidence: null,
    ocr_engine: null,
    ai_score: 8.0,
    ai_feedback: "Covered all 4 key concepts. Nothing substantive missing; the range bound is stated correctly.",
    ai_confidence: 0.91,
    ai_model: "gpt-4o",
    ai_concept_breakdown: {
      matched: [
        "hash has no ordering",
        "range query needs a scan under hashing",
        "BST supports ordered traversal",
        "O(log n + k) range",
      ],
      missed: [],
    },
    grading_status: "ai_suggested",
    review_reason: "subjective",
    final_score: null,
    examiner_comment: null,
    score_was_overridden: false,
    suspicion_score: 0,
  },
];

// --- GET /exams/{id}/sessions/{id}/proctor-events --------------------------

export const FLAGGED_SESSIONS = [
  {
    session_id: 823,
    student_id: 105,
    student_name: "Farhan Shaikh",
    exam_title: "Data Structures — Mid-term",
    suspicion_score: 76,
    status: "submitted",
    auto_submitted: true,
    breakdown: { multiple_faces: 28.8, tab_switch: 26.0, gaze_away: 12.4, face_absent: 9.0 },
    event_count: 14,
  },
  {
    session_id: 817,
    student_id: 72,
    student_name: "Ishaan Rathore",
    exam_title: "Data Structures — Mid-term",
    suspicion_score: 52,
    status: "in_progress",
    auto_submitted: false,
    breakdown: { tab_switch: 31.0, gaze_away: 14.6, face_absent: 6.4 },
    event_count: 9,
  },
  {
    session_id: 802,
    student_id: 58,
    student_name: "Tanvi Bhatia",
    exam_title: "Computer Networks — Unit Test 2",
    suspicion_score: 44,
    status: "submitted",
    auto_submitted: false,
    breakdown: { face_absent: 24.0, gaze_away: 20.2 },
    event_count: 7,
  },
];

export const PROCTOR_EVENTS = [
  { id: 5001, event_type: "tab_switch", severity: "medium", detail: "Left the exam window 1 time(s); hidden for 12s.", suspicion_delta: 10, occurred_at: "2026-09-12T09:41:22Z" },
  { id: 5002, event_type: "gaze_away", severity: "low", detail: "Gaze off-screen for 9s.", suspicion_delta: 2, occurred_at: "2026-09-12T09:47:05Z" },
  { id: 5003, event_type: "multiple_faces", severity: "high", detail: "2 faces detected in frame.", suspicion_delta: 29, occurred_at: "2026-09-12T09:52:40Z" },
  { id: 5004, event_type: "face_absent", severity: "medium", detail: "No face detected for 24s.", suspicion_delta: 12, occurred_at: "2026-09-12T10:03:18Z" },
  { id: 5005, event_type: "tab_switch", severity: "medium", detail: "Left the exam window 2 time(s); hidden for 31s.", suspicion_delta: 6, occurred_at: "2026-09-12T10:14:51Z" },
  { id: 5006, event_type: "tab_switch", severity: "high", detail: "Left the exam window 1 time(s); hidden for 8s.", suspicion_delta: 6, occurred_at: "2026-09-12T10:22:09Z" },
  { id: 5007, event_type: "other", severity: "medium", detail: "Exited fullscreen during the exam.", suspicion_delta: 2, occurred_at: "2026-09-12T10:22:14Z" },
];

// --- GET /grading/results --------------------------------------------------

export const RESULTS = [
  { session_id: 806, student_id: 63, student_name: "Sneha Iyer", exam_id: 41, exam_title: "Data Structures — Mid-term", total_score: 62.5, max_possible_score: 80, objective_score: 44, subjective_score: 18.5, negative_marks_deducted: 1.5, pending_review_count: 1, is_published: false, published_at: null, suspicion_score: 0, auto_submitted: false, submitted_at: "2026-09-12T10:52:00Z" },
  { session_id: 809, student_id: 84, student_name: "Meera Nambiar", exam_id: 41, exam_title: "Data Structures — Mid-term", total_score: 71, max_possible_score: 80, objective_score: 47, subjective_score: 24, negative_marks_deducted: 0, pending_review_count: 1, is_published: false, published_at: null, suspicion_score: 0, auto_submitted: false, submitted_at: "2026-09-12T10:58:00Z" },
  { session_id: 812, student_id: 77, student_name: "Ritika Deshpande", exam_id: 41, exam_title: "Data Structures — Mid-term", total_score: 58, max_possible_score: 80, objective_score: 40, subjective_score: 18, negative_marks_deducted: 2, pending_review_count: 1, is_published: false, published_at: null, suspicion_score: 8, auto_submitted: false, submitted_at: "2026-09-12T11:02:00Z" },
  { session_id: 823, student_id: 105, student_name: "Farhan Shaikh", exam_id: 41, exam_title: "Data Structures — Mid-term", total_score: 39, max_possible_score: 80, objective_score: 33, subjective_score: 6, negative_marks_deducted: 4, pending_review_count: 2, is_published: false, published_at: null, suspicion_score: 76, auto_submitted: true, submitted_at: "2026-09-12T11:00:00Z" },
  { session_id: 798, student_id: 49, student_name: "Arjun Pillai", exam_id: 38, exam_title: "Computer Networks — Unit Test 2", total_score: 48, max_possible_score: 60, objective_score: 32, subjective_score: 16, negative_marks_deducted: 0, pending_review_count: 0, is_published: true, published_at: "2026-09-11T09:15:00Z", suspicion_score: 3, auto_submitted: false, submitted_at: "2026-09-10T15:24:00Z" },
];

// --- GET /dashboard/student ------------------------------------------------

export const STUDENT_CARDS = [
  {
    exam_id: 41,
    title: "Data Structures — Mid-term",
    subject: "Computer Science",
    duration_minutes: 90,
    question_count: 20,
    scheduled_start: "2026-09-12T09:30:00Z",
    scheduled_end: "2026-09-12T12:30:00Z",
    state: "in_progress",
    session_id: 812,
    seconds_remaining: 2745,
    submitted_at: null,
    total_score: null,
    max_possible_score: null,
    score_percent: null,
  },
  {
    exam_id: 44,
    title: "Database Systems — End Semester",
    subject: "Computer Science",
    duration_minutes: 180,
    question_count: 20,
    scheduled_start: "2026-09-19T09:00:00Z",
    scheduled_end: "2026-09-19T12:30:00Z",
    state: "scheduled",
    session_id: null,
    seconds_remaining: null,
    submitted_at: null,
    total_score: null,
    max_possible_score: null,
    score_percent: null,
  },
  {
    exam_id: 38,
    title: "Computer Networks — Unit Test 2",
    subject: "Computer Science",
    duration_minutes: 60,
    question_count: 15,
    scheduled_start: "2026-09-10T14:00:00Z",
    scheduled_end: "2026-09-10T15:30:00Z",
    state: "under_review",
    session_id: 798,
    seconds_remaining: null,
    submitted_at: "2026-09-10T15:24:00Z",
    total_score: null,
    max_possible_score: null,
    score_percent: null,
  },
  {
    exam_id: 35,
    title: "Operating Systems — Quiz 3",
    subject: "Computer Science",
    duration_minutes: 30,
    question_count: 10,
    scheduled_start: "2026-09-08T11:00:00Z",
    scheduled_end: "2026-09-08T11:45:00Z",
    state: "published",
    session_id: 764,
    seconds_remaining: null,
    submitted_at: "2026-09-08T11:38:00Z",
    total_score: 26,
    max_possible_score: 30,
    score_percent: 86.7,
  },
  {
    exam_id: 29,
    title: "Discrete Mathematics — Quiz 2",
    subject: "Mathematics",
    duration_minutes: 30,
    question_count: 10,
    scheduled_start: "2026-08-29T10:00:00Z",
    scheduled_end: "2026-08-29T10:45:00Z",
    state: "published",
    session_id: 701,
    seconds_remaining: null,
    submitted_at: "2026-08-29T10:31:00Z",
    total_score: 17.5,
    max_possible_score: 30,
    score_percent: 58.3,
  },
];

// --- GET /exams/{id}/paper (student view, key stripped) --------------------

export const LIVE_PAPER = {
  exam_id: 41,
  session_id: 812,
  title: "Data Structures — Mid-term",
  subject: "Computer Science",
  duration_minutes: 90,
  status: "in_progress",
  started_at: "2026-09-12T09:32:00Z",
  server_time: "2026-09-12T10:26:15Z",
  seconds_remaining: 2745,
  questions: [
    {
      id: 201,
      subject: "Computer Science",
      topic: "Complexity",
      question_type: "mcq",
      difficulty: "easy",
      prompt: "What is the average-case time complexity of a lookup in a balanced binary search tree?",
      max_marks: 2,
      negative_marks: 0.5,
      image_url: null,
      options: [
        { id: 3001, text: "O(1)" },
        { id: 3002, text: "O(log n)" },
        { id: 3003, text: "O(n)" },
        { id: 3004, text: "O(n log n)" },
      ],
    },
    {
      id: 202,
      subject: "Computer Science",
      topic: "Heaps",
      question_type: "multi_select",
      difficulty: "medium",
      prompt: "Which of the following are true of a binary min-heap? Select all that apply.",
      max_marks: 3,
      negative_marks: 0.5,
      image_url: null,
      options: [
        { id: 3011, text: "The smallest element is always at the root" },
        { id: 3012, text: "It is a complete binary tree" },
        { id: 3013, text: "An in-order traversal yields sorted output" },
        { id: 3014, text: "Insertion is O(log n)" },
      ],
    },
    {
      id: 221,
      subject: "Computer Science",
      topic: "Trees",
      question_type: "short_answer",
      difficulty: "medium",
      prompt: "State the worst-case time complexity of search in an unbalanced binary search tree, and say why.",
      max_marks: 3,
      negative_marks: 0,
      word_limit: 60,
      image_url: null,
      options: [],
    },
    {
      id: 214,
      subject: "Computer Science",
      topic: "Trees",
      question_type: "long_answer",
      difficulty: "hard",
      prompt:
        "Explain why an AVL tree performs a rotation after insertion, and describe the difference between a single and a double rotation. Give the height condition that triggers each.",
      max_marks: 8,
      negative_marks: 0,
      word_limit: 300,
      image_url: null,
      options: [],
    },
    {
      id: 219,
      subject: "Computer Science",
      topic: "Trees",
      question_type: "image_upload",
      difficulty: "hard",
      prompt:
        "Trace the insertion of the keys 30, 20, 10 into an initially empty AVL tree. Show the tree after each insertion and mark the rotation performed. Photograph your working and upload it.",
      max_marks: 6,
      negative_marks: 0,
      image_url: null,
      options: [],
    },
  ],
  answers: [
    { question_id: 201, selected_option_ids: [3002], text_answer: null, image_answer_url: null },
    { question_id: 202, selected_option_ids: [3011, 3012], text_answer: null, image_answer_url: null },
    {
      question_id: 221,
      selected_option_ids: null,
      text_answer: "It is O(n) since the tree can become like a list.",
      image_answer_url: null,
    },
    {
      question_id: 214,
      selected_option_ids: null,
      text_answer:
        "After inserting a node the balance factor of some ancestor can become +2 or -2, which breaks the AVL invariant. A rotation is done to bring the height difference back to at most one so that searching stays logarithmic. If the new node was added on the outer side, a single rotation is enough. If it was added on the inner side then one rotation is not enough because it just moves the problem, so we do two rotations \u2014 first on the child, then on the node itself.",
      image_answer_url: null,
    },
  ],
};

/** Live proctoring status, as the websocket reports it. */
export const PROCTOR_STATUS = {
  session_id: 812,
  suspicion_score: 8,
  breakdown: { gaze_away: 6.4, tab_switch: 0 },
  event_count: 2,
  seconds_remaining: 2745,
  status: "in_progress",
  connection_accepted: true,
  warnings_issued: 1,
  max_warnings: 3,
  message: "You left the exam window for 12 seconds. This has been recorded for examiner review.",
};

/** Parsed output of a dropped DOCX, for the document-upload tab. */
export const PARSED_DOCUMENT = {
  filename: "DS_Midterm_QuestionBank.docx",
  size_kb: 148,
  detected: { mcq: 12, multi_select: 3, short_answer: 3, long_answer: 2 },
  questions: [
    { prompt: "What is the average-case time complexity of a lookup in a balanced BST?", type: "mcq", marks: 2, options: 4, confidence: 0.96 },
    { prompt: "Which of the following are true of a binary min-heap?", type: "multi_select", marks: 3, options: 4, confidence: 0.93 },
    { prompt: "State the worst-case complexity of search in an unbalanced BST, and say why.", type: "short_answer", marks: 3, options: 0, confidence: 0.88 },
    { prompt: "Explain why an AVL tree performs a rotation after insertion.", type: "long_answer", marks: 8, options: 0, confidence: 0.91 },
    // Deliberately low: the review step exists because parsing is not reliable.
    { prompt: "Trace the insertion of 30, 20, 10 into an empty AVL tree…", type: "long_answer", marks: 6, options: 0, confidence: 0.44 },
  ],
};

export const DEMO_EXAMINER = { name: "Prakriti Ghanekar", role: "Examiner" };
export const DEMO_STUDENT = { name: "Ritika Deshpande", role: "Student" };
