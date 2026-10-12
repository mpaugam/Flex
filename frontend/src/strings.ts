// Every user-facing string lives here so the UI can be translated later.
import type { AlignStatus, Slot } from "./types";

// Locale for dates and numbers. English only for now; switch it with the strings for i18n.
export const LOCALE = "en-GB";

export const strings = {
  appName: "Flex",
  tagline: "Track how your body changes, one aligned photo at a time.",

  auth: {
    signIn: "Sign in",
    createAccount: "Create account",
    username: "Username",
    password: "Password",
    usernameHint: "3 to 32 letters, digits, dots, dashes or underscores",
    passwordHint: "At least 8 characters",
    noAccount: "No account yet?",
    haveAccount: "Already have an account?",
    registrationClosed: "Registration is closed on this server.",
    sso: "Sign in with single sign-on",
    ssoFailed: "Single sign-on failed. Try again.",
    firstAccount: "The first account becomes the administrator.",
  },

  nav: {
    add: "Add entry",
    review: "Review",
    guides: "Guides",
    signOut: "Sign out",
    backToTimeline: "Back to timeline",
  },

  slots: {
    front: "Front",
    back: "Back",
    side: "Side",
    bonus: "Bonus",
  } satisfies Record<Slot, string>,

  status: {
    pending: "Aligning…",
    good: "Aligned",
    review: "Check alignment",
    poor: "Check alignment",
    manual: "Adjusted by hand",
  } satisfies Record<AlignStatus, string>,
  hints: {
    camera: "Camera distance or angle looks different",
    jump: "Moves more than its neighbours",
    reference: "Reference",
  },

  viewer: {
    empty: "No entries yet",
    emptyHint: "Add your first photos to start your timeline.",
    noPhoto: "No photo",
    bonusPhotos: "Bonus photos",
    sinceFirst: "since first entry",
    loading: "Loading…",
    timeline: "Timeline",
  },

  add: {
    title: "New entry",
    dropHint: "Drop a photo or click",
    replace: "Replace",
    remove: "Remove",
    date: "Date",
    dateFromPhoto: "From the photo",
    weight: "Weight",
    bodyFat: "Body fat",
    bonusLabel: "Bonus label",
    bonusLabelPlaceholder: "Flexed biceps",
    note: "Note",
    save: "Save entry",
    saving: "Saving…",
    cancel: "Cancel",
    needSomething: "Add at least one photo or a weight.",
    previewUnavailable: "Preview unavailable",
  },

  adjust: {
    open: "Adjust",
    title: "Adjust alignment",
    ghost: "Reference ghost",
    scale: "Scale",
    rotation: "Rotation",
    guides: "Guides",
    flicker: "Flicker",
    editJoints: "Move joints",
    editJointsHint: "Drag a joint that was detected in the wrong place. The alignment is recomputed from it.",
    copyPrevious: "Copy from previous entry",
    resetAuto: "Reset to auto",
    rerun: "Run detection again",
    makeReference: "Use as reference",
    isReference: "This is the reference photo of this timeline. It cannot be adjusted, but its joints can be corrected.",
    noLandmarks: "No joints were detected on this photo. Adjust it by hand.",
    keyboard: "Drag the photo or use the arrow keys (Shift for 5 px).",
    save: "Save",
    cancel: "Cancel",
    residual: "Residual",
    against: "Against the reference of",
  },

  review: {
    title: "Review",
    empty: "Nothing to review. Every photo is aligned.",
    suggestion: "Suggested reference",
    suggestionHint: "This photo is the closest to all the others. Using it as the reference usually lowers every residual.",
    useSuggestion: "Use as reference",
    reasons: {
      "no landmarks": "No joints detected",
      "too few landmarks": "Too few joints detected",
      "rotation too large": "Rotation looks wrong",
      "scale out of range": "Scale looks wrong",
      "large residual": "Joints do not line up",
      "residual above 1%": "Joints line up loosely",
      "many landmarks rejected": "Several joints ignored",
      "camera distance or angle looks different": "Camera distance or angle looks different",
      "reference has no landmarks": "The reference has no joints",
    } as Record<string, string>,
  },

  errors: {
    generic: "Something went wrong. Try again.",
    offline: "The server is unreachable.",
  },
} as const;
