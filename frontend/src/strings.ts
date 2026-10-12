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

  errors: {
    generic: "Something went wrong. Try again.",
    offline: "The server is unreachable.",
  },
} as const;
