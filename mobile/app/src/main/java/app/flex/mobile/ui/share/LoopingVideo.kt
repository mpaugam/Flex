package app.flex.mobile.ui.share

import android.graphics.SurfaceTexture
import android.media.MediaPlayer
import android.view.Surface
import android.view.TextureView
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.viewinterop.AndroidView
import java.io.File

/**
 * A muted MP4 playing in a loop. A TextureView rather than VideoView: it is drawn like any
 * view, so Compose's rounded clip applies (a SurfaceView punches through it).
 */
@Composable
fun LoopingVideo(file: File, modifier: Modifier = Modifier) {
    val player = remember { LoopPlayer() }
    DisposableEffect(Unit) { onDispose { player.release() } }
    AndroidView(
        factory = { context ->
            TextureView(context).apply {
                surfaceTextureListener = object : TextureView.SurfaceTextureListener {
                    override fun onSurfaceTextureAvailable(texture: SurfaceTexture, width: Int, height: Int) =
                        player.setSurface(Surface(texture))

                    override fun onSurfaceTextureDestroyed(texture: SurfaceTexture): Boolean {
                        player.setSurface(null)
                        return true
                    }

                    override fun onSurfaceTextureSizeChanged(texture: SurfaceTexture, width: Int, height: Int) = Unit

                    override fun onSurfaceTextureUpdated(texture: SurfaceTexture) = Unit
                }
            }
        },
        update = { player.setFile(file) },
        modifier = modifier,
    )
}

/** One MediaPlayer for the current surface and file; rebuilt when either changes. */
private class LoopPlayer {
    private var player: MediaPlayer? = null
    private var surface: Surface? = null
    private var file: File? = null

    fun setSurface(next: Surface?) {
        surface?.release()
        surface = next
        restart()
    }

    fun setFile(next: File) {
        if (next == file) return
        file = next
        restart()
    }

    private fun restart() {
        player?.release()
        player = null
        val s = surface ?: return
        val f = file ?: return
        player = MediaPlayer().apply {
            runCatching {
                setSurface(s)
                setDataSource(f.path)
                isLooping = true
                setVolume(0f, 0f)
                setOnPreparedListener { it.start() }
                prepareAsync()
            }
        }
    }

    fun release() {
        player?.release()
        player = null
        surface?.release()
        surface = null
    }
}
