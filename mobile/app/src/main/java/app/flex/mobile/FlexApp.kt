package app.flex.mobile

import android.app.Application
import app.flex.mobile.data.AppContainer

class FlexApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        ReminderWorker.schedule(this)
        HealthSyncWorker.schedule(this)
    }
}
