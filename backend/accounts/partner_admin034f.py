from django import forms
from django.contrib import admin, messages
from django.db import transaction
from .models import ReferralPartner, PartnerReferralCode, StudentUser
from .partner_access import send_invitation
import secrets

class PartnerCreationFormMixin:
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        if not self.instance.pk and 'code' in self.fields:self.fields['code'].required=False
    def clean_code(self):
        parent=getattr(super(),'clean_code',None)
        code=((parent() if parent else self.cleaned_data.get('code')) or '').strip().upper()
        if not code:
            code='TV'+secrets.token_hex(5).upper()
        if ReferralPartner.objects.exclude(pk=self.instance.pk).filter(code=code).exists() or PartnerReferralCode.objects.filter(code=code).exclude(partner_id=self.instance.pk).exists():
            raise forms.ValidationError('This referral code is already assigned.')
        return code
    def clean_partner_email(self):
        email=(self.cleaned_data.get('partner_email') or '').strip().lower()
        if email and StudentUser.objects.filter(email=email).exclude(pk=self.instance.owner_user_id).exists():
            raise forms.ValidationError('This email already belongs to an account; assign the existing owner user explicitly instead.')
        return email


def enhance_partner_admin(cls):
    base_form=cls.form
    class PartnerForm(PartnerCreationFormMixin, base_form):
        partner_email=forms.EmailField(label='Partner login email', required=False)
        class Meta(getattr(base_form, "Meta", object)):
            model=ReferralPartner
            fields='__all__'
    class Enhanced(cls):
        form=PartnerForm
        def get_list_display(self, request):
            return tuple(dict.fromkeys((*super().get_list_display(request), 'partner_email_status')))
        def get_readonly_fields(self,request,obj=None):
            return tuple(dict.fromkeys((*super().get_readonly_fields(request,obj),'partner_email_status')))
        def get_actions(self,request):
            actions=super().get_actions(request)
            if request.user.is_superuser:
                actions['resend_partner_invite']=(type(self).resend_partner_invite,'resend_partner_invite','Send secure dashboard invitations')
            return actions
        @admin.display(description='Partner login')
        def partner_email_status(self,obj):
            return obj.owner_user.email if obj and obj.pk and obj.owner_user_id else 'Not activated'
        def save_model(self,request,obj,form,change):
            email=form.cleaned_data.get('partner_email','')
            with transaction.atomic():
                if email and not obj.owner_user_id:
                    obj.owner_user=StudentUser.objects.create_user(email=email,password=None,is_active=True,email_verified=True)
                super().save_model(request,obj,form,change)
                if email and obj.owner_user_id:
                    def notify():
                        if not send_invitation(request,obj):
                            self.message_user(request,'Partner saved. Invitation not delivered; check mail configuration and resend.',level=messages.WARNING)
                    transaction.on_commit(notify)
        @admin.action(description='Send secure dashboard invitations')
        def resend_partner_invite(self,request,queryset):
            if not request.user.is_superuser: return
            sent=sum(1 for partner in queryset.select_related('owner_user') if send_invitation(request,partner))
            self.message_user(request,f'Sent {sent} invitation(s).',level=messages.INFO)
    Enhanced.__name__=cls.__name__
    return Enhanced
