# همراه هوشمند — نسخه ۱.۴.۰

اپلیکیشن آموزشی فارسی برای Android، با رابط اصلی HTML داخل WebView.

## ساخت APK
ساخت خودکار از مسیر GitHub Actions انجام می‌شود:
1. وارد زبانه Actions مخزن شوید.
2. گردش‌کار **Build Android APK** را انتخاب کنید.
3. روی **Run workflow** بزنید.
4. پس از موفقیت، فایل `hamrah-houshmand-debug-apk` را از بخش Artifacts همان اجرا دریافت کنید.

هر بار که روی شاخه main تغییر ثبت شود نیز ساخت خودکار اجرا می‌شود.

## ساختار
- `app/src/main/assets/index.html`: رابط و منطق برنامه نسخه ۱.۴.۰
- `app/src/main/java/com/hamrah/houshmand/MainActivity.kt`: پوسته Android و WebView
- `app/src/main/AndroidManifest.xml`: تنظیمات برنامه
- `.github/workflows/build-apk.yml`: ساخت APK در GitHub Actions

## پیش‌نیازهای ساخت
JDK 17، Gradle 8.9، Android Gradle Plugin 8.7.3 و Kotlin 2.0.21.

## نکته درباره هوش مصنوعی
کلید API در این مخزن قرار داده نشده است. برای اتصال سرویس هوش مصنوعی باید بعداً یک backend امن راه‌اندازی شود؛ کلید محرمانه نباید داخل HTML یا APK قرار بگیرد.
