package net.hydra.assistant

import android.app.Application

/** Kept deliberately thin: no DI graph, no background services at startup. */
class HydraApp : Application()
