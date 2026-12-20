package app.flex.mobile.data

import app.flex.mobile.data.api.Entry

/** One measurement of a session: its API field, its label, how to read it from an entry, and
 * whether it is a skinfold (millimetres in every unit system) or tape (cm, or in). */
class Measure(val key: String, val label: String, val skinfold: Boolean = false, val of: (Entry) -> Double?)

/** Every measurement, in the order of the forms. arm_cm and thigh_cm predate left and right. */
val MEASURES = listOf(
    Measure("waist_cm", "Waist") { it.waist_cm },
    Measure("chest_cm", "Chest") { it.chest_cm },
    Measure("neck_cm", "Neck") { it.neck_cm },
    Measure("shoulders_cm", "Shoulders") { it.shoulders_cm },
    Measure("hips_cm", "Hips") { it.hips_cm },
    Measure("abdomen_cm", "Abdomen") { it.abdomen_cm },
    Measure("arm_left_cm", "Arm, left") { it.arm_left_cm },
    Measure("arm_right_cm", "Arm, right") { it.arm_right_cm },
    Measure("arm_cm", "Arm, side not set") { it.arm_cm },
    Measure("forearm_left_cm", "Forearm, left") { it.forearm_left_cm },
    Measure("forearm_right_cm", "Forearm, right") { it.forearm_right_cm },
    Measure("thigh_left_cm", "Thigh, left") { it.thigh_left_cm },
    Measure("thigh_right_cm", "Thigh, right") { it.thigh_right_cm },
    Measure("thigh_cm", "Thigh, side not set") { it.thigh_cm },
    Measure("calf_left_cm", "Calf, left") { it.calf_left_cm },
    Measure("calf_right_cm", "Calf, right") { it.calf_right_cm },
    Measure("skinfold_abdominal_mm", "Skinfold, abdominal", skinfold = true) { it.skinfold_abdominal_mm },
    Measure("skinfold_suprailiac_mm", "Skinfold, suprailiac", skinfold = true) { it.skinfold_suprailiac_mm },
    Measure("skinfold_thigh_mm", "Skinfold, thigh", skinfold = true) { it.skinfold_thigh_mm },
)

/** When the measurements were taken, as the API spells it, with its label. */
val CONDITIONS = listOf("morning_fasted" to "Morning, fasted", "post_workout" to "After a workout", "other" to "Other")

fun conditionsLabel(value: String?): String? = CONDITIONS.firstOrNull { it.first == value }?.second
