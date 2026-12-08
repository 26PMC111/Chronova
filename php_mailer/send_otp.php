<?php
/**
 * Chronova - PHPMailer Real OTP Dispatcher
 * Sender: chronovawatches1@gmail.com
 */

require __DIR__ . '/PHPMailer/PHPMailer.php';
require __DIR__ . '/PHPMailer/SMTP.php';
require __DIR__ . '/PHPMailer/Exception.php';

use PHPMailer\PHPMailer\PHPMailer;
use PHPMailer\PHPMailer\Exception;

// Parse parameters from CLI or GET/POST
$email = $argv[1] ?? $_POST['email'] ?? $_GET['email'] ?? '';
$otp   = $argv[2] ?? $_POST['otp'] ?? $_GET['otp'] ?? '';
$name  = $argv[3] ?? $_POST['name'] ?? $_GET['name'] ?? 'Horology Patron';

if (empty($email) || empty($otp)) {
    echo json_encode([
        'success' => false,
        'error'   => 'Missing recipient email or OTP code.'
    ]);
    exit(1);
}

// Credentials for Chronova Mailer
$smtp_user = getenv('EMAIL_HOST_USER');
// Replace with the 16-character Google App Password once provided
$smtp_pass = getenv('EMAIL_HOST_PASSWORD');

$mail = new PHPMailer(true);

try {
    // Server settings
    $mail->isSMTP();

    // Fast, reliable Google SMTP delivery (Port 587 STARTTLS)
    $mail->Host       = 'smtp.gmail.com';
    $mail->SMTPAuth   = true;
    $mail->Username   = $smtp_user;
    $mail->Password   = $smtp_pass;
    $mail->SMTPSecure = PHPMailer::ENCRYPTION_STARTTLS;
    $mail->Port       = 587;
    $mail->Timeout    = 15;
    $mail->CharSet    = 'UTF-8';

    // Recipients
    $mail->setFrom($smtp_user, 'Chronova Luxury Timepieces');
    $mail->addAddress($email, $name);
    $mail->addReplyTo($smtp_user, 'Chronova Concierge');

    // Content
    $mail->isHTML(true);
    $mail->Subject = "{$otp} is your Chronova Verification Code";

    // Simple Clean HTML - No boxes, no wrappers, no heavy graphics
    $safe_name = htmlspecialchars($name);
    $mail->Body = "
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset='utf-8'>
    </head>
    <body style='font-family: Arial, sans-serif; font-size: 15px; color: #222222; line-height: 1.6; margin: 0; padding: 16px;'>
      <p>Greetings {$safe_name},</p>
      <p>Your Chronova verification code is: <b style='font-size: 22px; letter-spacing: 2px; color: #000000;'>{$otp}</b></p>
      <p>This code will expire in 10 minutes. Please do not share this code with anyone.</p>
      <p>If you did not request this code, you can safely ignore this email.</p>
      <br>
      <p>Regards,<br>Chronova Luxury Timepieces</p>
    </body>
    </html>
    ";

    $mail->AltBody = "Greetings {$name},\n\nYour Chronova verification code is: {$otp}\n\nThis code will expire in 10 minutes. Please do not share this code with anyone.\n\nIf you did not request this code, you can safely ignore this email.\n\nRegards,\nChronova Luxury Timepieces";

    $mail->send();

    echo json_encode([
        'success' => true,
        'message' => "OTP code dispatched to {$email} via PHPMailer SMTP."
    ]);
    exit(0);

} catch (Exception $e) {
    echo json_encode([
        'success' => false,
        'error'   => "PHPMailer error: " . $mail->ErrorInfo
    ]);
    exit(1);
}
