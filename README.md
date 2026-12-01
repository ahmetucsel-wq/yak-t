# Araç Yakıt Takip Sistemi

CSV şablonunuzdaki alanlara göre hazırlanmış, Türkçe arayüzlü web uygulaması. Giriş gerektirir; kayıtlar SQLite veritabanında saklanır. CSV dosyası içe aktarabilir ve Excel uyumlu UTF-8 CSV olarak dışa aktarabilirsiniz.

## Yerel kurulum

Python 3.10 veya üzeri gereklidir.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
export SECRET_KEY="uzun-ve-rastgele-bir-gizli-anahtar"
export ADMIN_USERNAME="admin"
export ADMIN_PASSWORD="guclu-bir-parola"
python app.py
```

Windows PowerShell'de değişkenleri örneğin `$env:SECRET_KEY="..."` biçiminde ayarlayın. Ardından `http://localhost:5000` adresini açın. İlk çalıştırmada `ADMIN_USERNAME` ve `ADMIN_PASSWORD` ile bir yönetici hesabı oluşturulur. Güvenlik için varsayılan kullanıcı/parola yoktur. Mevcut veritabanında kullanıcı varsa bu değişkenleri değiştirmek o hesabın parolasını değiştirmez.

## Yayına alma

Flask uyumlu bir Python barındırma servisi kullanın. Ortam değişkenleri olarak `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` ayarlayın; uygulamayı `gunicorn app:app` komutuyla çalıştırın (Gunicorn'ı ayrıca yükleyin). HTTPS arkasında `COOKIE_SECURE=1` ayarlayın. Kalıcı disk kullanın ve `DATABASE_PATH` ile SQLite dosya yolunu bu diske yönlendirin. Gizli anahtar ve parolaları kaynak koduna veya GitHub'a eklemeyin.

## Özellikler

- Kullanıcı adı/parola girişi ve oturum kapatma
- Plaka, şoför, tarih, gidilen km, alınan litre ve birim fiyat kaydı
- Kayıt arama, silme ve toplam km/litre/tutar özeti
- `;` ayraçlı CSV şablonunu indirme, CSV içe/dışa aktarma
- Türkçe karakterli UTF-8 ve eski Türkçe CSV kodlamaları için içe aktarma desteği

CSV başlıkları: `Sıra No;Plaka;Şoför Adı;Tarih;Gidilen Km;Alınan Litre;B.Fiyatı`
