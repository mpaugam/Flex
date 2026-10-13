package app.flex.mobile.ui.capture

import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke

/** Head top and feet lines, as fractions of the frame height: some margin on both sides,
 * which the alignment and the display frame need. */
private const val HEAD = 0.08f
private const val FEET = 0.92f

/**
 * Guide for a first session, when the slot has no reference photo yet: a standing
 * silhouette (facing, or in profile for the side slot) between the head and feet lines, and a
 * centre line. Arms slightly away from the body, feet hip-width, as the capture guide asks.
 */
@Composable
fun GenericGuide(slot: String, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val dash = PathEffect.dashPathEffect(floatArrayOf(18f, 12f))
        val line = Color.White.copy(alpha = 0.55f)
        val body = Color.White.copy(alpha = 0.8f)
        // Head and feet lines, centre line.
        for (y in listOf(HEAD, FEET)) {
            drawLine(line, Offset(0f, size.height * y), Offset(size.width, size.height * y), 2f, pathEffect = dash)
        }
        drawLine(line, Offset(size.width / 2, 0f), Offset(size.width / 2, size.height), 1.5f, pathEffect = dash)
        drawPath(if (slot == "side") profile(size) else facing(size), body, style = Stroke(4f, pathEffect = dash))
    }
}

/** Front or back: symmetric outline. Units: body height h from HEAD to FEET, centred. */
private fun DrawScope.facing(size: Size): Path {
    val h = size.height * (FEET - HEAD)
    val cx = size.width / 2
    fun x(f: Float) = cx + f * h
    fun y(f: Float) = size.height * HEAD + f * h
    return Path().apply {
        // Head.
        addOval(androidx.compose.ui.geometry.Rect(x(-0.055f), y(0f), x(0.055f), y(0.13f)))
        // Neck, shoulders, arm down to the hand, back up the inside of the arm, waist, leg,
        // crotch, other leg, mirrored.
        moveTo(x(-0.03f), y(0.13f))
        lineTo(x(-0.03f), y(0.16f))
        lineTo(x(-0.13f), y(0.19f)) // shoulder
        lineTo(x(-0.17f), y(0.33f)) // elbow
        lineTo(x(-0.2f), y(0.47f)) // hand
        lineTo(x(-0.16f), y(0.48f))
        lineTo(x(-0.13f), y(0.34f))
        lineTo(x(-0.1f), y(0.27f)) // armpit
        lineTo(x(-0.09f), y(0.42f)) // waist
        lineTo(x(-0.11f), y(0.52f)) // hip
        lineTo(x(-0.1f), y(0.75f)) // knee
        lineTo(x(-0.09f), y(0.97f)) // ankle
        lineTo(x(-0.12f), y(1f)) // foot
        lineTo(x(-0.04f), y(1f))
        lineTo(x(-0.04f), y(0.75f))
        lineTo(x(0f), y(0.54f)) // crotch
        lineTo(x(0.04f), y(0.75f))
        lineTo(x(0.04f), y(1f))
        lineTo(x(0.12f), y(1f))
        lineTo(x(0.09f), y(0.97f))
        lineTo(x(0.1f), y(0.75f))
        lineTo(x(0.11f), y(0.52f))
        lineTo(x(0.09f), y(0.42f))
        lineTo(x(0.1f), y(0.27f))
        lineTo(x(0.13f), y(0.34f))
        lineTo(x(0.16f), y(0.48f))
        lineTo(x(0.2f), y(0.47f))
        lineTo(x(0.17f), y(0.33f))
        lineTo(x(0.13f), y(0.19f))
        lineTo(x(0.03f), y(0.16f))
        lineTo(x(0.03f), y(0.13f))
    }
}

/** Side: profile facing left, arm along the body. */
private fun DrawScope.profile(size: Size): Path {
    val h = size.height * (FEET - HEAD)
    val cx = size.width / 2
    fun x(f: Float) = cx + f * h
    fun y(f: Float) = size.height * HEAD + f * h
    return Path().apply {
        addOval(androidx.compose.ui.geometry.Rect(x(-0.06f), y(0f), x(0.05f), y(0.13f)))
        moveTo(x(0.0f), y(0.13f))
        lineTo(x(-0.04f), y(0.18f)) // throat
        lineTo(x(-0.07f), y(0.24f)) // chest
        lineTo(x(-0.06f), y(0.42f)) // belly
        lineTo(x(-0.06f), y(0.52f))
        lineTo(x(-0.05f), y(0.75f)) // knee
        lineTo(x(-0.04f), y(0.97f))
        lineTo(x(-0.1f), y(1f)) // toes
        lineTo(x(0.04f), y(1f)) // heel
        lineTo(x(0.04f), y(0.75f))
        lineTo(x(0.06f), y(0.55f)) // glutes
        lineTo(x(0.04f), y(0.42f)) // lower back
        lineTo(x(0.06f), y(0.24f)) // upper back
        lineTo(x(0.03f), y(0.16f))
        lineTo(x(0.03f), y(0.13f))
        // Arm along the body.
        moveTo(x(0.01f), y(0.2f))
        lineTo(x(0.0f), y(0.47f))
    }
}
