 # Kivy_Ethernet_FileTransfer.py
# تطبيق بايثون + Kivy ليسهل مشاركة الملفات عبر سلك إيثرنت بين حاسبتين على ويندوز
# ملاحظات مهمة (اقرأ قبل التشغيل):
# - يجب تشغيل البرنامج كـ "Run as Administrator" لأننا نستخدم أوامر نظام (netsh, net share, powershell).
# - هذا السكربت يضبط الإعدادات على الحاسبة المحلية فقط. لتجربة سريعة، شغّل التطبيق على الحاسبتين.
# - في وضع "Auto IP" نستخدم 192.168.137.1 و 192.168.137.2 (شبكة فرعية خاصة) — كل حاسبة تختار إما .1 أو .2
# - مخصص لويندوز. لا يعمل على لينكس/ماك إلا بعد تعديل الأوامر.

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.popup import Popup
from kivy.clock import mainthread
from kivy.core.window import Window
import subprocess
import threading
import shutil
import os
import time

Window.size = (800, 550)

# ---------- وظائف النظام (ويندوز) ----------

def run_cmd(cmd):
    """تشغيل أمر بصمت وجمع الناتج (string)."""
    try:
        res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return res.stdout + res.stderr
    except Exception as e:
        return str(e)


def set_static_ip(interface_name, ip_address, subnet_mask='255.255.255.0'):
    """يضبط IP ثابت على الانترفيس المطلوب.
    ملاحظة: اسم الانترفيس غالبًا "Ethernet" أو "Local Area Connection" حسب النظام."""
    cmd = f'netsh interface ip set address name="{interface_name}" static {ip_address} {subnet_mask}'
    return run_cmd(cmd)


def enable_file_sharing():
    """يفعل قواعد جدار الحماية الخاصة بمشاركة الملفات والاكتشاف الشبكي.
    يحتاج Powershell (موجود على ويندوز 10+)."""
    cmds = [
        'powershell -Command "Set-NetFirewallRule -DisplayGroup \"File And Printer Sharing\" -Enabled True"',
        'powershell -Command "Set-NetFirewallRule -DisplayGroup \"Network Discovery\" -Enabled True"'
    ]
    out = ''
    for c in cmds:
        out += run_cmd(c) + "\n"
    return out


def create_net_share(share_name, folder_path):
    """ينشئ مشاركة عبر net share للملف/المجلد المطلوب.
    يعطي الكل صلاحية Full.
    """
    folder_path_escaped = folder_path.replace('/', '\\')
    cmd = f'net share {share_name}="{folder_path_escaped}" /grant:everyone,full'
    return run_cmd(cmd)


def remove_net_share(share_name):
    cmd = f'net share {share_name} /delete /y'
    return run_cmd(cmd)

# ---------- وظائف النقل والولوج ----------

def open_remote_path(remote_ip):
    """يفتح نافذة مستكشف الملفات للوصول إلى الـ SMB للآي بي المعطى."""
    path = f'\\\\{remote_ip}'
    return run_cmd(f'start {path}')


def copy_from_remote(remote_ip, share_name, filename, destination_folder):
    """ينسخ ملف من المشاركة على الجهاز البعيد إلى مجلد محلي."""
    src = f'\\\\{remote_ip}\\{share_name}\\{filename}'
    dst = os.path.join(destination_folder, os.path.basename(filename))
    try:
        shutil.copy(src, dst)
        return f'Copied to {dst}'
    except Exception as e:
        return str(e)

# ---------- واجهة Kivy ----------

class MainLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation='vertical', spacing=8, padding=10, **kwargs)

        self.interface_input = TextInput(text='Ethernet', multiline=False, size_hint=(1, None), height=30)
        self.add_widget(Label(text='اسم واجهة الشبكة (Interface name):'))
        self.add_widget(self.interface_input)

        # أيبيهات
        row1 = BoxLayout(size_hint=(1, None), height=40)
        self.local_ip_input = TextInput(text='192.168.137.1', multiline=False)
        self.remote_ip_input = TextInput(text='192.168.137.2', multiline=False)
        row1.add_widget(Label(text='Local IP:', size_hint=(None, 1), width=80))
        row1.add_widget(self.local_ip_input)
        row1.add_widget(Label(text='Remote IP:', size_hint=(None, 1), width=90))
        row1.add_widget(self.remote_ip_input)
        self.add_widget(row1)

        # أزرار إعداد تلقائي
        btn_row = BoxLayout(size_hint=(1, None), height=40)
        btn_set_ip = Button(text='Set Local IP (Static)')
        btn_set_ip.bind(on_press=self.on_set_ip)
        btn_auto = Button(text='Auto Mode (set local & enable sharing)')
        btn_auto.bind(on_press=self.on_auto_mode)
        btn_row.add_widget(btn_set_ip)
        btn_row.add_widget(btn_auto)
        self.add_widget(btn_row)

        # تفعيل المشاركة
        btn_share_folder = Button(text='Share Folder (Choose Folder)')
        btn_share_folder.bind(on_press=self.on_choose_folder)
        self.add_widget(btn_share_folder)

        # زر فتح المجلد المشترك على الجهاز البعيد
        btn_open_remote = Button(text='Open Remote Machine (Explorer)')
        btn_open_remote.bind(on_press=self.on_open_remote)
        self.add_widget(btn_open_remote)

        # File chooser لنسخ من المجلد المحلي
        self.add_widget(Label(text='Select local destination folder (for copied files):'))
        self.dest_chooser = FileChooserIconView(dirselect=True)
        self.dest_chooser.path = os.path.expanduser('~')
        self.add_widget(self.dest_chooser)

        # نسخ ملف من بعيد
        copy_row = BoxLayout(size_hint=(1, None), height=40)
        self.remote_share_input = TextInput(text='SharedFolder', multiline=False)
        self.remote_file_input = TextInput(text='file.txt', multiline=False)
        btn_copy = Button(text='Copy File From Remote')
        btn_copy.bind(on_press=self.on_copy_remote)
        copy_row.add_widget(Label(text='Share name:', size_hint=(None, 1), width=90))
        copy_row.add_widget(self.remote_share_input)
        copy_row.add_widget(Label(text='Filename:', size_hint=(None, 1), width=80))
        copy_row.add_widget(self.remote_file_input)
        copy_row.add_widget(btn_copy)
        self.add_widget(copy_row)

        # لمخرجات الأوامر
        self.output = TextInput(text='Console output...', readonly=True)
        self.add_widget(self.output)

        # تخزين حالة المشاركة
        self.current_share = None

    def log(self, msg):
        @mainthread
        def _append():
            self.output.text = f"[{time.strftime('%H:%M:%S')}] {msg}\n" + self.output.text
        _append()

    # ---------- أحداث الأزرار ----------
    def on_set_ip(self, instance):
        interface = self.interface_input.text.strip()
        ip = self.local_ip_input.text.strip()
        self.log(f'Setting IP {ip} on {interface}...')
        threading.Thread(target=self._set_ip_thread, args=(interface, ip), daemon=True).start()

    def _set_ip_thread(self, interface, ip):
        out = set_static_ip(interface, ip)
        self.log(out)

    def on_auto_mode(self, instance):
        """الوضع التلقائي: يفعل المشاركة ويضبط الـ IP المحلي.
        تذكر: لتوصيل اثنين تلقائيًا، شغّل التطبيق على الجهاز الثاني وعدّل الـ IP يدوياً أو بنفس الطريقة.
        """
        interface = self.interface_input.text.strip()
        ip = self.local_ip_input.text.strip()
        self.log('Running Auto Mode...')
        threading.Thread(target=self._auto_thread, args=(interface, ip), daemon=True).start()

    def _auto_thread(self, interface, ip):
        out1 = set_static_ip(interface, ip)
        self.log(out1)
        out2 = enable_file_sharing()
        self.log(out2)
        self.log('Auto mode finished. Now choose a folder to share.')

    def on_choose_folder(self, instance):
        content = BoxLayout(orientation='vertical')
        chooser = FileChooserIconView(dirselect=True)
        chooser.path = os.path.expanduser('~')
        content.add_widget(chooser)
        row = BoxLayout(size_hint=(1, None), height=40)
        btn_ok = Button(text='Share this folder')
        btn_cancel = Button(text='Cancel')
        row.add_widget(btn_ok)
        row.add_widget(btn_cancel)
        content.add_widget(row)

        popup = Popup(title='Choose folder to share', content=content, size_hint=(0.9, 0.9))

        def do_share(instance):
            selected = chooser.path
            share_name = 'SharedFolder'
            self.log(f'Creating share {share_name} => {selected} ...')
            threading.Thread(target=self._share_thread, args=(share_name, selected), daemon=True).start()
            popup.dismiss()

        btn_ok.bind(on_press=do_share)
        btn_cancel.bind(on_press=lambda x: popup.dismiss())
        popup.open()

    def _share_thread(self, share_name, folder_path):
        out = create_net_share(share_name, folder_path)
        self.current_share = share_name
        self.log(out)
        self.log('Share created. Remote can access: \\\\your_local_ip\\' + share_name)

    def on_open_remote(self, instance):
        remote = self.remote_ip_input.text.strip()
        self.log(f'Opening remote explorer for {remote} ...')
        threading.Thread(target=lambda: self.log(open_remote_path(remote)), daemon=True).start()

    def on_copy_remote(self, instance):
        remote = self.remote_ip_input.text.strip()
        share = self.remote_share_input.text.strip()
        filename = self.remote_file_input.text.strip()
        dest = self.dest_chooser.path
        self.log(f'Copying {filename} from {remote}\\{share} to {dest} ...')
        threading.Thread(target=self._copy_thread, args=(remote, share, filename, dest), daemon=True).start()

    def _copy_thread(self, remote, share, filename, dest):
        out = copy_from_remote(remote, share, filename, dest)
        self.log(out)


class EthernetTransferApp(App):
    def build(self):
        self.title = 'Ethernet File Transfer Helper - Kivy'
        return MainLayout()


if __name__ == '__main__':
    EthernetTransferApp().run()
