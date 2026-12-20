package app.flex.mobile.ui.timeline

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.PhotoCamera
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.flex.mobile.data.FramingResult
import app.flex.mobile.data.SlotTips
import app.flex.mobile.ui.common.slotName

/** The state of the check after an upload, as a glass pill over the photo. [result] is null
 * while the server works. */
@Composable
fun FramingCheckPill(result: FramingResult?, modifier: Modifier = Modifier) {
    Surface(
        shape = CircleShape,
        color = Color.Black.copy(alpha = 0.6f),
        contentColor = Color.White,
        modifier = modifier.semantics { liveRegion = LiveRegionMode.Polite },
    ) {
        Row(Modifier.padding(horizontal = 14.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            when (result) {
                null -> CircularProgressIndicator(Modifier.size(16.dp), color = Color.White, strokeWidth = 2.dp)
                is FramingResult.Done ->
                    Icon(Icons.Filled.CheckCircle, contentDescription = null, tint = Color(0xFF22C55E), modifier = Modifier.size(18.dp))
                else -> Icon(Icons.Outlined.Schedule, contentDescription = null, modifier = Modifier.size(18.dp))
            }
            Spacer(Modifier.width(8.dp))
            Text(
                when (result) {
                    null -> "Checking framing…"
                    is FramingResult.Done -> "Framing looks good"
                    else -> "Framing check unfinished"
                },
                style = MaterialTheme.typography.labelLarge,
            )
        }
    }
}

/** What to change in the photos just taken, while the user is still in front of the camera.
 * [imported]: photos from the gallery, replaced by picking others instead of a retake. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FramingTipsSheet(tips: List<SlotTips>, imported: Boolean = false, onRetake: () -> Unit, onKeep: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    ModalBottomSheet(
        onDismissRequest = onKeep,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = colors.surface,
    ) {
        Column(
            Modifier.verticalScroll(rememberScrollState()).padding(start = 24.dp, end = 24.dp, bottom = 16.dp),
        ) {
            Text("Framing tips", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
            Text(
                if (imported) "Compared with your reference photos. Another photo replaces this one."
                else "Compared with your reference photos. A retake replaces the photo.",
                style = MaterialTheme.typography.bodyMedium,
                color = colors.onSurfaceVariant,
                modifier = Modifier.padding(top = 4.dp, bottom = 16.dp),
            )
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                tips.forEach { slot ->
                    Surface(
                        shape = RoundedCornerShape(16.dp),
                        color = colors.surfaceContainerHigh,
                        modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp),
                    ) {
                        Row(Modifier.padding(horizontal = 16.dp, vertical = 14.dp)) {
                            Text(
                                slotName(slot.slot),
                                style = MaterialTheme.typography.bodyLarge,
                                fontWeight = FontWeight.SemiBold,
                                modifier = Modifier.width(64.dp),
                            )
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                slot.tips.forEach { tip ->
                                    Text(tip.replaceFirstChar { it.uppercase() }, style = MaterialTheme.typography.bodyLarge)
                                }
                            }
                        }
                    }
                }
            }
            Button(onClick = onRetake, modifier = Modifier.padding(top = 24.dp).fillMaxWidth().height(56.dp)) {
                Icon(if (imported) Icons.Outlined.PhotoLibrary else Icons.Filled.PhotoCamera, contentDescription = null, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text(
                    when {
                        imported && tips.size == 1 -> "Choose another ${slotName(tips[0].slot).lowercase()} photo"
                        imported -> "Choose ${tips.size} other photos"
                        tips.size == 1 -> "Retake ${slotName(tips[0].slot).lowercase()}"
                        else -> "Retake ${tips.size} photos"
                    },
                )
            }
            TextButton(onClick = onKeep, modifier = Modifier.padding(top = 4.dp).fillMaxWidth().height(48.dp)) {
                Text(if (tips.size == 1) "Keep it" else "Keep them")
            }
        }
    }
}
