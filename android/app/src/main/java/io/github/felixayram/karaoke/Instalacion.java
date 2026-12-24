package io.github.felixayram.karaoke;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.util.Log;

/** Respuesta de Android a Puente.instalar: pide confirmación o avisa si falló. Si salió bien, la app ya se reinició. */
public class Instalacion extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        int e = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        Log.i("Karaoke", "instalación: " + e + " " + i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));
        Principal a = Puente.act;
        if (e == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent q = i.getParcelableExtra(Intent.EXTRA_INTENT);
            if (a != null && q != null && !i.getBooleanExtra("callado", false)) a.startActivity(q);
            else c.getPackageManager().getPackageInstaller().abandonSession(i.getIntExtra(PackageInstaller.EXTRA_SESSION_ID, 0));
        } else if (e != PackageInstaller.STATUS_SUCCESS && e != PackageInstaller.STATUS_FAILURE_ABORTED && a != null && !i.getBooleanExtra("callado", false))
            a.decir("Android no pudo instalar la versión nueva. Bajala desde la página del proyecto.");
    }
}
