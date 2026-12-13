package app.flex.mobile.ui.timeline

import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.api.FramingHint
import app.flex.mobile.data.framingText
import kotlinx.coroutines.delay

/** Amber that reads on the dark glass over a photo (the theme's Warn is for light surfaces). */
private val WarnOnGlass = Color(0xFFFBBF24)

/**
 * The framing hints of a photo as a small warning chip laid over it (bottom left), so the
 * photo keeps the same size with or without hints. A tap opens the full sentence in a pill;
 * it closes by itself after 4 s, on a second tap, or when the session changes ([session]).
 * Being drawn above the photo stage, the chip takes its own taps: they never step sessions.
 */
@Composable
fun FramingChip(hints: List<FramingHint>, session: Any, modifier: Modifier = Modifier) {
    if (hints.isEmpty()) return
    val text = "Framing: " + hints.joinToString(", ") { framingText(it) }
    var open by remember(session) { mutableStateOf(false) }
    LaunchedEffect(open, session) {
        if (open) {
            delay(4000)
            open = false
        }
    }
    Surface(
        onClick = { open = !open },
        shape = RoundedCornerShape(18.dp),
        color = Color.Black.copy(alpha = 0.6f),
        contentColor = Color.White,
        modifier = modifier
            .animateContentSize()
            .semantics { contentDescription = if (open) text else "Framing warning. $text" },
    ) {
        Row(
            Modifier.padding(horizontal = if (open) 12.dp else 8.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Outlined.WarningAmber, contentDescription = null, tint = WarnOnGlass, modifier = Modifier.size(20.dp))
            if (open) {
                Spacer(Modifier.width(8.dp))
                Text(text, style = MaterialTheme.typography.labelLarge, maxLines = 4)
            }
        }
    }
}
