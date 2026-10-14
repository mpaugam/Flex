package app.flex.mobile.ui.timeline

import android.graphics.Bitmap
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Matrix
import android.graphics.Paint
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.material3.MaterialTheme

/**
 * One photo placed in its timeline's display frame exactly like the web viewer:
 * image pixels -> canonical units (height 1) -> alignment matrix (reference frame) ->
 * display frame -> screen. One resampling, from the display variant.
 */
@Composable
fun AlignedPhoto(
    bitmap: Bitmap?,
    matrix: List<Double>,
    frame: List<Double>,
    modifier: Modifier = Modifier,
    ghost: Bitmap? = null,
    ghostMatrix: List<Double>? = null,
    ghostAlpha: Float = 0.35f,
    /** Even colours: the timeline's colour_gain (r, g, b) for the photo and the ghost. */
    gain: List<Double>? = null,
    ghostGain: List<Double>? = null,
) {
    val paint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
    Canvas(modifier.background(MaterialTheme.colorScheme.surfaceVariant)) {
        val scale = size.height / frame[3].toFloat()
        drawIntoCanvas { canvas ->
            fun draw(image: Bitmap, m: List<Double>, alpha: Int, g: List<Double>?) {
                paint.alpha = alpha
                paint.colorFilter = gainFilter(g)
                canvas.nativeCanvas.drawBitmap(image, screenMatrix(image, m, frame, scale), paint)
            }
            bitmap?.let { draw(it, matrix, 255, gain) }
            if (ghost != null && ghostMatrix != null) draw(ghost, ghostMatrix, (ghostAlpha * 255).toInt(), ghostGain)
        }
    }
}

/** Per-channel gains as a colour matrix, like the web viewer's SVG feColorMatrix: display only,
 * the photo itself is never changed. */
private fun gainFilter(gain: List<Double>?): ColorMatrixColorFilter? {
    if (gain == null || gain.size != 3) return null
    val m = ColorMatrix()
    m.setScale(gain[0].toFloat(), gain[1].toFloat(), gain[2].toFloat(), 1f)
    return ColorMatrixColorFilter(m)
}

fun screenMatrix(image: Bitmap, svg: List<Double>, frame: List<Double>, scale: Float): Matrix {
    val m = Matrix()
    m.setScale(1f / image.height, 1f / image.height) // pixels -> canonical (height 1)
    val align = Matrix()
    // SVG matrix(a, b, c, d, e, f): x' = a x + c y + e, y' = b x + d y + f.
    align.setValues(
        floatArrayOf(
            svg[0].toFloat(), svg[2].toFloat(), svg[4].toFloat(),
            svg[1].toFloat(), svg[3].toFloat(), svg[5].toFloat(),
            0f, 0f, 1f,
        ),
    )
    m.postConcat(align)
    m.postTranslate(-frame[0].toFloat(), -frame[1].toFloat())
    m.postScale(scale, scale)
    return m
}
