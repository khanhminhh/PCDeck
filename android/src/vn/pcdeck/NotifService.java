package vn.pcdeck;

import android.app.Notification;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.Icon;
import android.os.Bundle;
import android.os.Parcelable;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;
import android.util.Base64;

import java.io.ByteArrayOutputStream;
import java.util.HashMap;
import java.util.Map;

/** Đọc thông báo của Messenger, Zalo, Discord trên tablet và đưa vào NotifStore. */
public class NotifService extends NotificationListenerService {
    static final Map<String, String> APPS = new HashMap<>();
    static {
        APPS.put("com.facebook.orca", "Messenger");
        APPS.put("com.facebook.mlite", "Messenger");
        APPS.put("com.facebook.katana", "Facebook");
        APPS.put("com.zing.zalo", "Zalo");
        APPS.put("com.discord", "Discord");
    }

    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        String app = APPS.get(sbn.getPackageName());
        if (app == null) return;
        Notification n = sbn.getNotification();
        if ((n.flags & Notification.FLAG_GROUP_SUMMARY) != 0) return;   // thông báo gộp "3 tin nhắn mới"
        if ((n.flags & Notification.FLAG_ONGOING_EVENT) != 0) return;   // cuộc gọi, đang tải...
        Bundle ex = n.extras;
        if (ex == null) return;

        CharSequence title = ex.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE);
        if (title == null) title = ex.getCharSequence(Notification.EXTRA_TITLE);
        CharSequence text = null;

        // Kiểu MessagingStyle: lấy tin cuối cùng kèm người gửi
        Parcelable[] msgs = ex.getParcelableArray(Notification.EXTRA_MESSAGES);
        if (msgs != null && msgs.length > 0 && msgs[msgs.length - 1] instanceof Bundle) {
            Bundle last = (Bundle) msgs[msgs.length - 1];
            CharSequence t = last.getCharSequence("text");
            CharSequence sender = last.getCharSequence("sender");
            if (t != null) {
                boolean group = ex.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE) != null;
                text = (group && sender != null) ? sender + ": " + t : t;
            }
        }
        if (text == null) text = ex.getCharSequence(Notification.EXTRA_BIG_TEXT);
        if (text == null) text = ex.getCharSequence(Notification.EXTRA_TEXT);
        if (title == null && text == null) return;

        NotifStore.Item it = new NotifStore.Item();
        it.key = sbn.getKey();
        it.pkg = sbn.getPackageName();
        it.app = app;
        it.title = title == null ? app : title.toString();
        it.text = text == null ? "" : text.toString();
        it.time = sbn.getPostTime();
        it.intent = n.contentIntent;
        it.avatar = avatar(n);
        NotifStore.put(it);
    }

    private String avatar(Notification n) {
        try {
            Icon ic = n.getLargeIcon();
            if (ic == null) return null;
            Drawable d = ic.loadDrawable(this);
            if (d == null) return null;
            Bitmap b;
            if (d instanceof BitmapDrawable && ((BitmapDrawable) d).getBitmap() != null) {
                b = Bitmap.createScaledBitmap(((BitmapDrawable) d).getBitmap(), 96, 96, true);
            } else {
                b = Bitmap.createBitmap(96, 96, Bitmap.Config.ARGB_8888);
                Canvas c = new Canvas(b);
                d.setBounds(0, 0, 96, 96);
                d.draw(c);
            }
            ByteArrayOutputStream os = new ByteArrayOutputStream();
            b.compress(Bitmap.CompressFormat.JPEG, 80, os);
            return "data:image/jpeg;base64," + Base64.encodeToString(os.toByteArray(), Base64.NO_WRAP);
        } catch (Throwable t) {
            return null;
        }
    }
}
