package vn.pcdeck;

import android.app.PendingIntent;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

/** Danh sách tin nhắn mới, giữ trong bộ nhớ của app (tối đa 80 tin). */
public final class NotifStore {
    public static final class Item {
        String id, key, pkg, app, title, text, avatar;
        long time;
        PendingIntent intent;
    }

    public interface Listener { void onChanged(); }

    private static final List<Item> items = new ArrayList<>();
    private static Listener listener;
    private static long seq = 0;

    public static synchronized void setListener(Listener l) { listener = l; }

    private static void changed() {
        Listener l = listener;
        if (l != null) l.onChanged();
    }

    /** Thêm hoặc cập nhật theo key thông báo (cùng cuộc trò chuyện thì gộp lại). */
    public static void put(Item it) {
        synchronized (NotifStore.class) {
            Iterator<Item> i = items.iterator();
            while (i.hasNext()) {
                Item x = i.next();
                if (x.key.equals(it.key) && x.text != null && x.text.equals(it.text)) return; // trùng hệt
                if (x.key.equals(it.key)) i.remove();
            }
            it.id = Long.toString(++seq);
            items.add(0, it);
            while (items.size() > 80) items.remove(items.size() - 1);
        }
        changed();
    }

    public static Item take(String id) {
        Item found = null;
        synchronized (NotifStore.class) {
            Iterator<Item> i = items.iterator();
            while (i.hasNext()) {
                Item x = i.next();
                if (x.id.equals(id)) { found = x; i.remove(); break; }
            }
        }
        changed();
        return found;
    }

    public static void clear() {
        synchronized (NotifStore.class) { items.clear(); }
        changed();
    }

    public static synchronized String json() {
        JSONArray a = new JSONArray();
        try {
            for (Item x : items) {
                JSONObject o = new JSONObject();
                o.put("id", x.id);
                o.put("pkg", x.pkg);
                o.put("app", x.app);
                o.put("title", x.title == null ? "" : x.title);
                o.put("text", x.text == null ? "" : x.text);
                o.put("time", x.time);
                if (x.avatar != null) o.put("avatar", x.avatar);
                a.put(o);
            }
        } catch (Exception ignored) { }
        return a.toString();
    }
}
